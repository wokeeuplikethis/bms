from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import socket
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from app.models.legislation import LawSource, LegalDocument
from app.services.legal_text import split_legal_text, store_legal_snapshot


API_BASE = "http://actual.pravo.gov.ru:8000/api/ebpi"
API_HOST = "actual.pravo.gov.ru"
API_PORT = 8000
USER_AGENT = "BMS/1.0 (official legal text ingestion; https://pravo.gov.ru/)"
MAX_API_RESPONSE_BYTES = 8 * 1024 * 1024

TARGET_LAWS = (
    {
        "number": "44-ФЗ",
        "title_contains": "контрактной системе в сфере закупок",
    },
    {
        "number": "223-ФЗ",
        "title_contains": "закупках товаров, работ, услуг отдельными видами юридических лиц",
    },
)


class _OfficialLawHtmlParser(HTMLParser):
    """Extract the official consolidated act body while preserving block boundaries."""

    BLOCK_TAGS = {
        "address", "article", "blockquote", "dd", "div", "dl", "dt",
        "h1", "h2", "h3", "h4", "h5", "h6", "li", "ol", "p",
        "section", "table", "tbody", "thead", "tfoot", "tr", "ul",
    }
    IGNORED_TAGS = {"head", "style", "script", "title", "noscript"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.ignored: list[str] = []
        self.body_seen = False
        self.in_body = False

    def _newline(self) -> None:
        if self.parts and not self.parts[-1].endswith("\n"):
            self.parts.append("\n")

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if tag in self.IGNORED_TAGS:
            self.ignored.append(tag)
            return
        if self.ignored:
            return
        if tag == "body":
            self.body_seen = True
            self.in_body = True
            return
        if tag in self.BLOCK_TAGS:
            self._newline()
        elif tag == "br":
            self._newline()
        elif tag in {"td", "th"}:
            self.parts.append(" ")

    def handle_startendtag(self, tag: str, attrs) -> None:
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if self.ignored:
            if tag == self.ignored[-1]:
                self.ignored.pop()
            return
        if tag == "body":
            self.in_body = False
            return
        if tag in self.BLOCK_TAGS:
            self._newline()
        elif tag in {"td", "th"}:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if self.ignored:
            return
        if self.body_seen and not self.in_body:
            return
        self.parts.append(data)


def parse_official_law_html(payload: str) -> str:
    if not payload or len(payload) > MAX_API_RESPONSE_BYTES:
        raise ValueError("Официальный текст пуст или превышает допустимый размер")
    parser = _OfficialLawHtmlParser()
    parser.feed(payload)
    parser.close()
    raw = "".join(parser.parts).replace("\xa0", " ").replace("\u00ad", "")
    lines = []
    for line in raw.replace("\r", "\n").split("\n"):
        normalized = re.sub(r"[ \t\f\v]+", " ", line).strip()
        if normalized:
            lines.append(normalized)
    text = "\n".join(lines)
    if len(text) < 1000:
        raise ValueError("Официальная HTML-редакция не содержит достаточно текста")
    return text


def map_official_status(value: str | None) -> str:
    normalized = (value or "").strip().casefold()
    if normalized in {"действует с изменениями", "действует без изменений"}:
        return "in_force"
    if normalized in {"не вступил в силу", "не вступила в силу"}:
        return "not_yet_in_force"
    if normalized in {"утратил силу", "отменен", "не действует", "не применяется"}:
        return "repealed"
    return "unverified"


def parse_official_date(value: str | None) -> date | None:
    if not value:
        return None
    raw = str(value).strip()
    if re.fullmatch(r"\d{8}", raw):
        try:
            return date(int(raw[:4]), int(raw[4:6]), int(raw[6:8]))
        except ValueError:
            return None
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def build_official_search_query(number: str) -> list[dict]:
    return [
        {"AttrId": 4, "AttrMode": 1, "IDParams": [{"Id": 107, "Param": 0}]},
        {"AttrId": 6, "AttrMode": 1, "Words": [number]},
        {"AttrId": 999, "AttrMode": 1, "Words": [100, "date", "", 0, 0]},
    ]


def select_official_redactions(redactions: list[dict]) -> list[dict]:
    """Return the current official edition plus complete, officially prepared future editions."""
    current = next(
        (
            item for item in redactions
            if item.get("actual") is True
            and item.get("redstatus") == "актуальная"
            and item.get("redofficial") is True
            and item.get("redcompleted") is True
            and item.get("contentcomplete") is True
            and item.get("hascontent") is True
        ),
        None,
    )
    if current is None:
        raise ValueError("Портал не предоставил завершённую актуальную редакцию")

    selected_by_date = {str(current.get("reddate")): current}
    for item in redactions:
        if (
            item.get("redstatus") == "не вступившая"
            and item.get("redofficial") is True
            and item.get("redcompleted") is True
            and item.get("contentcomplete") is True
            and item.get("hascontent") is True
        ):
            key = str(item.get("reddate") or "")
            if not key or key == str(current.get("reddate")):
                continue
            existing = selected_by_date.get(key)
            if existing is None or int(item.get("redid") or 0) > int(existing.get("redid") or 0):
                selected_by_date[key] = item

    return sorted(
        selected_by_date.values(),
        key=lambda item: (str(item.get("reddate") or ""), int(item.get("redid") or 0)),
    )


def _validate_source(source: LawSource) -> None:
    if source.allowed_host != API_HOST:
        raise ValueError("Официальный API разрешён только на фиксированном домене actual.pravo.gov.ru")
    parsed = urlparse(source.feed_url or "")
    if (
        parsed.scheme != "http"
        or parsed.hostname != API_HOST
        or parsed.port != API_PORT
        or parsed.path.rstrip("/") != "/api/ebpi/attrsearch"
        or parsed.username
        or parsed.password
    ):
        raise ValueError("Адрес официального API не совпадает с разрешённым endpoint")

    try:
        addresses = socket.getaddrinfo(API_HOST, API_PORT, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError("Не удалось разрешить официальный домен правовой информации") from exc
    if not addresses:
        raise ValueError("Официальный домен не вернул сетевые адреса")
    for result in addresses:
        address = ipaddress.ip_address(result[4][0])
        if not address.is_global:
            raise ValueError("Официальный API разрешается во внутренний сетевой адрес")


def _get_json(client: httpx.Client, path: str, params: dict) -> dict:
    response = client.get(f"{API_BASE}{path}", params=params)
    if response.url.scheme != "http" or response.url.host != API_HOST or response.url.port != API_PORT:
        raise ValueError("Официальный API перенаправил запрос на неожиданный адрес")
    response.raise_for_status()
    if len(response.content) > MAX_API_RESPONSE_BYTES:
        raise ValueError("Ответ официального API превышает допустимый размер")
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError("Официальный API вернул неожиданный формат JSON")
    if payload.get("error"):
        raise ValueError(str(payload["error"])[:500])
    return payload


def _find_target_document(client: httpx.Client, target: dict) -> dict:
    payload = _get_json(
        client,
        "/attrsearch/",
        {
            "bpa": "ebpi",
            "q": json.dumps(build_official_search_query(target["number"]), ensure_ascii=False),
        },
    )
    candidates = []
    for item in payload.get("docs") or []:
        title = re.sub(r"\s+", " ", str(item.get("docnames") or "")).strip()
        if target["title_contains"].casefold() not in title.casefold():
            continue
        if re.search(r"внесении\s+изменений", title, re.IGNORECASE):
            continue
        candidates.append(item)
    if not candidates:
        raise ValueError(f"В официальном банке не найден основной текст {target['number']}")
    active = [item for item in candidates if map_official_status(item.get("docstate")) == "in_force"]
    return active[0] if active else candidates[0]


def _fetch_redactions(client: httpx.Client, document_hash: str) -> tuple[list[dict], str | None]:
    payload = _get_json(
        client,
        "/redactions/",
        {
            "bpa": "ebpi",
            "t": json.dumps({"hash": document_hash, "ttl": 3}, ensure_ascii=False),
        },
    )
    redactions = payload.get("redactions")
    if not isinstance(redactions, list):
        raise ValueError("Официальный API не вернул список редакций")
    return redactions, payload.get("serverdate")


def _fetch_redaction_text(client: httpx.Client, redaction_id: int) -> str:
    payload = _get_json(
        client,
        "/redtext",
        {"bpa": "ebpi", "t": str(redaction_id), "ttl": "0"},
    )
    html = payload.get("redtext")
    if not isinstance(html, str) or payload.get("error"):
        raise ValueError(f"Не удалось получить текст официальной редакции {redaction_id}")
    return parse_official_law_html(html)


def _document_title(metadata: dict) -> str:
    passing = re.sub(r"\s+", " ", str(metadata.get("docpassing") or "")).strip()
    name = re.sub(r"\s+", " ", str(metadata.get("docnames") or "")).strip()
    title = f"{passing} — {name}" if passing else name
    return title[:1000]


def sync_pravo_consolidated_source(db: Session, source: LawSource) -> dict:
    """Import current and announced future consolidated versions of the core procurement laws."""
    _validate_source(source)
    result = {
        "items_seen": 0,
        "items_created": 0,
        "items_updated": 0,
        "versions_created": 0,
        "chunks_created": 0,
        "changes_created": 0,
        "errors": [],
        "documents": [],
    }

    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
        "Cache-Control": "no-cache",
    }
    with httpx.Client(
        timeout=httpx.Timeout(40.0, connect=12.0),
        follow_redirects=False,
        trust_env=False,
        headers=headers,
    ) as client:
        for target in TARGET_LAWS:
            try:
                metadata = _find_target_document(client, target)
                document_hash = str(metadata.get("dochash") or "")
                if not re.fullmatch(r"[a-fA-F0-9]{64}", document_hash):
                    raise ValueError(f"Официальный API не вернул корректный hash для {target['number']}")

                redactions, serverdate = _fetch_redactions(client, document_hash)
                selected = select_official_redactions(redactions)
                document = db.query(LegalDocument).filter(
                    LegalDocument.source_id == source.id,
                    LegalDocument.external_id == document_hash,
                ).first()
                is_new_document = document is None
                if document is None:
                    document = LegalDocument(
                        source_id=source.id,
                        external_id=document_hash,
                        title=_document_title(metadata),
                        summary=None,
                        document_url=f"http://actual.pravo.gov.ru/content/content.html#hash={document_hash}",
                        document_type="normative_base_text",
                        legal_status=map_official_status(metadata.get("docstate")),
                        published_at=None,
                        content_hash=hashlib.sha256(document_hash.encode("utf-8")).hexdigest(),
                        raw_metadata={},
                        territory_level="federal",
                        territory_code="RU",
                        procurement_law="44_fz" if target["number"] == "44-ФЗ" else "223_fz",
                    )
                    db.add(document)
                    db.flush()

                prepared_versions = []
                for redaction in selected:
                    redaction_id = int(redaction["redid"])
                    effective_from = parse_official_date(redaction.get("reddate"))
                    if effective_from is None:
                        raise ValueError(f"Не распознана дата редакции {redaction_id}")
                    full_text = _fetch_redaction_text(client, redaction_id)
                    chunks = split_legal_text(full_text)
                    if len(chunks) < 10:
                        raise ValueError(
                            f"Структура официального текста {target['number']} распознана неполно "
                            f"(найдено фрагментов: {len(chunks)})"
                        )
                    content_hash = hashlib.sha256(full_text.encode("utf-8")).hexdigest()
                    legal_status = (
                        "not_yet_in_force"
                        if redaction.get("redstatus") == "не вступившая"
                        else map_official_status(metadata.get("docstate"))
                    )
                    prepared_versions.append({
                        "redaction": redaction,
                        "effective_from": effective_from,
                        "full_text": full_text,
                        "content_hash": content_hash,
                        "legal_status": legal_status,
                        "chunk_count": len(chunks),
                    })

                # The same text can be listed for several dates. Keep one snapshot until its
                # content actually changes, so an unchanged future edition cannot downgrade
                # the currently applicable version.
                unique_versions = []
                for item in prepared_versions:
                    if unique_versions and unique_versions[-1]["content_hash"] == item["content_hash"]:
                        unique_versions[-1]["redaction"] = item["redaction"]
                        continue
                    unique_versions.append(item)

                for index, item in enumerate(unique_versions):
                    next_date = (
                        unique_versions[index + 1]["effective_from"]
                        if index + 1 < len(unique_versions)
                        else None
                    )
                    effective_to = next_date - timedelta(days=1) if next_date else None
                    redaction = item["redaction"]
                    version_result = store_legal_snapshot(
                        db,
                        document.id,
                        item["full_text"],
                        f"http://actual.pravo.gov.ru/content/content.html#hash={document_hash}",
                        version_label=str(redaction.get("redcaption") or "")[:160] or None,
                        effective_from=item["effective_from"],
                        effective_to=effective_to,
                        legal_status=item["legal_status"],
                    )
                    if version_result["created"]:
                        result["versions_created"] += 1
                        result["chunks_created"] += version_result["chunks"]
                        result["changes_created"] += version_result["changes"]
                    result["items_updated"] += int(version_result["created"])

                current = next((item for item in prepared_versions if item["redaction"].get("actual")), None)
                if current is None:
                    raise ValueError(f"Для {target['number']} отсутствует актуальная редакция")
                current_redaction = current["redaction"]
                document.title = _document_title(metadata)
                document.summary = (
                    f"Официальная консолидированная редакция: "
                    f"{current_redaction.get('redcaption') or current_redaction.get('reddate')}. "
                    f"Статус: {metadata.get('docstate') or 'не подтверждён'}."
                )[:5000]
                document.document_url = f"http://actual.pravo.gov.ru/content/content.html#hash={document_hash}"
                document.document_type = "normative_base_text"
                document.territory_level = "federal"
                document.territory_code = "RU"
                document.procurement_law = "44_fz" if target["number"] == "44-ФЗ" else "223_fz"
                document.legal_status = map_official_status(metadata.get("docstate"))
                document.content_hash = current["content_hash"]
                document.raw_metadata = {
                    "adapter": "actual-pravo-ebpi",
                    "official_document_hash": document_hash,
                    "document_id": metadata.get("docid"),
                    "document_number": metadata.get("docpass0number"),
                    "document_date": metadata.get("docpass0date"),
                    "document_state": metadata.get("docstate"),
                    "server_date": serverdate,
                    "current_redaction": {
                        "id": current_redaction.get("redid"),
                        "date": current_redaction.get("reddate"),
                        "caption": current_redaction.get("redcaption"),
                        "official": current_redaction.get("redofficial"),
                    },
                    "future_redactions": [
                        {
                            "id": item["redaction"].get("redid"),
                            "date": item["redaction"].get("reddate"),
                            "caption": item["redaction"].get("redcaption"),
                        }
                        for item in prepared_versions
                        if item["redaction"].get("redstatus") == "не вступившая"
                    ],
                }
                document.last_seen_at = datetime.now(timezone.utc)
                if is_new_document:
                    result["items_created"] += 1
                result["items_seen"] += 1
                result["documents"].append({
                    "number": target["number"],
                    "title": document.title,
                    "current_redaction": current_redaction.get("redcaption"),
                    "future_editions": sum(
                        1 for item in prepared_versions
                        if item["redaction"].get("redstatus") == "не вступившая"
                    ),
                })
                # Commit each law independently: a malformed edition of one act
                # must not roll back a successfully imported different act.
                db.commit()
            except Exception as exc:
                db.rollback()
                result["errors"].append(f"{target['number']}: {str(exc)[:500]}")

    if result["items_seen"] == 0:
        raise ValueError("; ".join(result["errors"]) or "Официальные тексты не получены")
    return result
