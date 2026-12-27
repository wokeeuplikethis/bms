import hashlib
import ipaddress
import re
import socket
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse
from uuid import UUID

import httpx
from sqlalchemy.orm import Session

from app.models.legislation import LawSource, LegalDocument, SourceSyncRun

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
MAX_FEED_BYTES = 3 * 1024 * 1024
MAX_ITEMS = 250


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
        feed_url = _safe_feed_url(source)
        with httpx.Client(timeout=httpx.Timeout(20.0), follow_redirects=False, headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8", "Cache-Control": "no-cache", "Accept-Language": "ru-RU,ru;q=0.9", "Referer": "https://www.nalog.gov.ru/rn77/"}) as client:
            response = client.get(feed_url)
            response.raise_for_status()
            if len(response.content) > MAX_FEED_BYTES:
                raise ValueError("RSS-лента превышает допустимый размер 3 МБ")
            items = parse_feed(response.content)

        created = updated = 0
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
                )
                db.add(document)
                created += 1
            else:
                if document.content_hash != digest:
                    updated += 1
                document.title = item["title"]
                document.summary = item["summary"]
                document.document_url = item["url"]
                document.published_at = item["published_at"]
                document.content_hash = digest
                document.raw_metadata = item["raw_metadata"]
                document.last_seen_at = datetime.now(timezone.utc)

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
