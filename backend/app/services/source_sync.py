import hashlib
import ipaddress
from html.parser import HTMLParser
import re
import socket
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlparse
from uuid import UUID

import httpx
from sqlalchemy.orm import Session

from app.models.legislation import LawSource, LegalDocument, SourceSyncRun
from app.services.pravo_consolidated import sync_pravo_consolidated_source

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
MAX_FEED_BYTES = 3 * 1024 * 1024

MAX_ITEMS = 250


class _VetisListingParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.current_href = None
        self.current_text = []
        self.items = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            attrs_map = dict(attrs)
            href = attrs_map.get("href", "")
            if re.fullmatch(r"/vetrf/news/\d+\.html", href):
                self.current_href = href
                self.current_text = []

    def handle_data(self, data):
        if self.current_href:
            value = data.strip()
            if value:
                self.current_text.append(value)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self.current_href:
            title = re.sub(r"\s+", " ", " ".join(self.current_text)).strip()
            if title and title.lower() not in {"подробнее", "печать"}:
                self.items.append((self.current_href, title))
            self.current_href = None
            self.current_text = []


class _VetisArticleParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.capture_tag = None
        self.current = []
        self.blocks = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in {"h1", "h2", "h3", "h4", "p", "li"}:
            self.capture_tag = tag
            self.current = []

    def handle_data(self, data):
        if self.capture_tag:
            value = data.strip()
            if value:
                self.current.append(value)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == self.capture_tag:
            value = re.sub(r"\s+", " ", " ".join(self.current)).strip()
            if value:
                self.blocks.append((tag, value))
            self.capture_tag = None
            self.current = []


def parse_vetis_listing(payload: str, base_url: str) -> list[dict]:
    parser = _VetisListingParser()
    parser.feed(payload)
    items = []
    seen = set()
    for path, title in parser.items:
        url = urljoin(base_url, path)
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname not in {"vetrf.ru", "www.vetrf.ru"} or url in seen:
            continue
        seen.add(url)
        items.append({
            "external_id": url,
            "title": title[:1000],
            "summary": None,
            "url": url,
            "published_at": None,
            "raw_metadata": {"adapter": "vetrf-html"},
        })
    if not items:
        raise ValueError("Страница новостей ВетИС не содержит распознанных публикаций")
    return items[:MAX_ITEMS]


def parse_vetis_article(payload: str) -> dict:
    parser = _VetisArticleParser()
    parser.feed(payload)
    blocks = parser.blocks
    title_index = next((index for index, (tag, value) in enumerate(blocks) if tag in {"h1", "h2", "h3", "h4"} and len(value) > 20), None)
    title = blocks[title_index][1] if title_index is not None else ""
    body_blocks = blocks[title_index + 1:] if title_index is not None else [item for item in blocks if item[0] in {"p", "li"}]
    text = " ".join(value for tag, value in body_blocks if tag in {"p", "li"})
    month_names = {
        "января": 1, "февраля": 2, "марта": 3, "апреля": 4,
        "мая": 5, "июня": 6, "июля": 7, "августа": 8,
        "сентября": 9, "октября": 10, "ноября": 11, "декабря": 12,
    }
    published_at = None
    match = re.search(r"(\d{1,2})\s+(января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)\s+(\d{4})", payload, re.IGNORECASE)
    if match:
        try:
            published_at = datetime(int(match.group(3)), month_names[match.group(2).lower()], int(match.group(1)), tzinfo=timezone(timedelta(hours=3)))
        except ValueError:
            published_at = None
    return {"title": title[:1000] or None, "summary": text[:5000] or None, "published_at": published_at}


def _safe_feed_url(source: LawSource) -> str:
    if not source.feed_url:
        raise ValueError("Для источника не настроена RSS/Atom-лента")
    parsed = urlparse(source.feed_url)
    if parsed.scheme != "https" or parsed.hostname != source.allowed_host:
        raise ValueError("Адрес ленты не прошёл проверку HTTPS/разрешённого домена")
    if parsed.username or parsed.password or not parsed.hostname:
        raise ValueError("Недопустимый адрес ленты")
    try:
        for result in socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM):
            address = ipaddress.ip_address(result[4][0])
            if not address.is_global:
                raise ValueError("Лента разрешается во внутренний адрес")
    except socket.gaierror as exc:
        raise ValueError("Не удалось разрешить домен источника") from exc
    return source.feed_url


def _text(parent: ET.Element, names: tuple[str, ...]) -> str:
    for child in parent.iter():
        local = child.tag.rsplit("}", 1)[-1].lower()
        if local in names and child.text:
            return child.text.strip()
    return ""


def _entry_link(entry: ET.Element) -> str:
    for child in entry:
        if child.tag.rsplit("}", 1)[-1].lower() == "link":
            href = child.attrib.get("href")
            if href:
                return href.strip()
            if child.text:
                return child.text.strip()
    return ""


def _parse_date(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
    except (TypeError, ValueError, OverflowError):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
        except ValueError:
            return None


def parse_feed(payload: bytes) -> list[dict]:
    root = ET.fromstring(payload)
    root_name = root.tag.rsplit("}", 1)[-1].lower()
    if root_name not in {"rss", "feed", "rdf"}:
        raise ValueError("Источник вернул не RSS/Atom XML; публикации не импортированы")
    entries = [node for node in root.iter() if node.tag.rsplit("}", 1)[-1].lower() in {"item", "entry"}]
    if not entries:
        channel = next((child for child in root if child.tag.rsplit("}", 1)[-1].lower() == "channel"), None)
        child_names = [child.tag.rsplit("}", 1)[-1] for child in list(channel)[:20]] if channel is not None else []
        raise ValueError(f"RSS/Atom-лента не содержит записей (root={root_name}, channel_children={child_names})")
    parsed_items = []
    for entry in entries[:MAX_ITEMS]:
        title = _text(entry, ("title",))
        link = _entry_link(entry)
        external_id = _text(entry, ("guid", "id")) or link
        if not title or not link or not external_id:
            continue
        description = _text(entry, ("description", "summary", "content"))
        description = re.sub(r"<[^>]*>", " ", description)
        description = re.sub(r"\s+", " ", description).strip()[:5000]
        published = _text(entry, ("pubdate", "published", "updated", "date"))
        parsed_items.append({
            "external_id": external_id[:1200],
            "title": title[:1000],
            "summary": description or None,
            "url": link[:2000],
            "published_at": _parse_date(published),
            "raw_metadata": {"feed_date": published[:100]},
        })
    if not parsed_items:
        raise ValueError("RSS/Atom содержит записи, но в них отсутствуют обязательные title/link/id")
    return parsed_items


def sync_source(db: Session, source: LawSource) -> dict:
    run = SourceSyncRun(source_id=source.id, status="running", items_seen=0, items_created=0, items_updated=0)
    db.add(run)
    db.commit()
    try:
        if source.access_mode == "pravo_consolidated":
            result = sync_pravo_consolidated_source(db, source)
            now = datetime.now(timezone.utc)
            errors = result.get("errors") or []
            source.last_checked_at = now
            source.last_success_at = now
            source.last_error = "; ".join(errors)[:2000] if errors else None
            run.status = "partial" if errors else "success"
            run.items_seen = result["items_seen"]
            run.items_created = result["items_created"]
            run.items_updated = result["items_updated"]
            run.error = source.last_error
            run.finished_at = now
            db.commit()
            return {
                "source": source.slug,
                "status": run.status,
                "items_seen": run.items_seen,
                "items_created": run.items_created,
                "items_updated": run.items_updated,
                "versions_created": result["versions_created"],
                "chunks_created": result["chunks_created"],
                "changes_created": result["changes_created"],
                "documents": result["documents"],
                "errors": errors,
            }

        feed_url = _safe_feed_url(source)
        with httpx.Client(timeout=httpx.Timeout(20.0), follow_redirects=False, headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8", "Cache-Control": "no-cache", "Accept-Language": "ru-RU,ru;q=0.9", "Referer": (source.website_url or feed_url)}) as client:
            response = client.get(feed_url)
            response.raise_for_status()
            if len(response.content) > MAX_FEED_BYTES:
                raise ValueError("RSS-лента превышает допустимый размер 3 МБ")
            if source.access_mode == "rss":
                items = parse_feed(response.content)
            elif source.access_mode == "html" and source.slug == "vetrf-news":
                items = parse_vetis_listing(response.text, str(response.url))
                enriched = []
                for item in items[:12]:
                    try:
                        article_url = urlparse(item["url"])
                        if article_url.scheme != "https" or article_url.hostname != source.allowed_host:
                            continue
                        article_response = client.get(item["url"])
                        article_response.raise_for_status()
                        detail = parse_vetis_article(article_response.text)
                        if detail["title"]:
                            item["title"] = detail["title"]
                        item["summary"] = detail["summary"]
                        item["published_at"] = detail["published_at"]
                    except (httpx.HTTPError, ValueError):
                        pass
                    enriched.append(item)
                items = enriched
                if not items:
                    raise ValueError("Не удалось получить публикации ВетИС")
            else:
                raise ValueError("Для источника не настроен поддерживаемый способ получения данных")

        from app.models.applicability import ApplicabilityRule
        from app.services.applicability import classify_document_topics, recalculate_applicability

        rules = db.query(ApplicabilityRule).filter(ApplicabilityRule.is_active.is_(True)).all()
        default_level = source.default_territory_level or "unknown"
        default_code = source.default_territory_code
        created = updated = 0
        affected_documents = []
        for item in items:
            digest = hashlib.sha256((item["title"] + "\n" + (item["summary"] or "") + "\n" + item["url"]).encode("utf-8")).hexdigest()
            document = db.query(LegalDocument).filter(
                LegalDocument.source_id == source.id,
                LegalDocument.external_id == item["external_id"],
            ).first()
            if document is None:
                document = LegalDocument(
                    source_id=source.id, external_id=item["external_id"], title=item["title"],
                    summary=item["summary"], document_url=item["url"], document_type=source.content_class,
                    legal_status="informational" if source.content_class == "official_news" else "unverified",
                    published_at=item["published_at"], content_hash=digest, raw_metadata=item["raw_metadata"],
                    territory_level=default_level, territory_code=default_code,
                    topics=classify_document_topics(item["title"], item["summary"], rules),
                )
                db.add(document)
                created += 1
                affected_documents.append(document)
            else:
                content_changed = document.content_hash != digest
                if content_changed:
                    updated += 1
                document.title = item["title"]
                document.summary = item["summary"]
                document.document_url = item["url"]
                document.published_at = item["published_at"]
                document.content_hash = digest
                document.raw_metadata = item["raw_metadata"]
                document.last_seen_at = datetime.now(timezone.utc)

                classification_changed = False
                # Fill only unclassified fields; preserve admin-reviewed metadata.
                if (document.territory_level or "unknown") == "unknown" and default_level != "unknown" and default_code:
                    document.territory_level = default_level
                    document.territory_code = default_code
                    classification_changed = True
                if not document.topics:
                    topics = classify_document_topics(item["title"], item["summary"], rules)
                    if topics:
                        document.topics = topics
                        classification_changed = True
                if content_changed or classification_changed:
                    affected_documents.append(document)

        if affected_documents:
            db.flush()
            affected_document_ids = list({item.id for item in affected_documents if item.id is not None})
            if affected_document_ids:
                recalculate_applicability(db, document_ids=affected_document_ids)

        now = datetime.now(timezone.utc)
        source.last_checked_at = now
        source.last_success_at = now
        source.last_error = None
        run.status = "success"
        run.items_seen = len(items)
        run.items_created = created
        run.items_updated = updated
        run.finished_at = now
        db.commit()
        return {"source": source.slug, "status": "success", "items_seen": len(items), "items_created": created, "items_updated": updated}
    except Exception as exc:
        db.rollback()
        source = db.get(LawSource, source.id)
        run = db.get(SourceSyncRun, run.id)
        now = datetime.now(timezone.utc)
        source.last_checked_at = now
        source.last_error = str(exc)[:2000]
        run.status = "failed"
        run.error = str(exc)[:2000]
        run.finished_at = now
        db.commit()
        return {"source": source.slug, "status": "failed", "error": str(exc)[:500]}
