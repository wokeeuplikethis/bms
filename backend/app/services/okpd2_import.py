import csv
import hashlib
import io
import re
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
import httpx
from openpyxl import load_workbook
from datetime import date

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.okpd2 import Okpd2CatalogMeta, Okpd2Code

CODE_RE = re.compile(r"^\d{2}(?:\.\d{1,2}){0,4}$")
SOURCE_URL = "https://rosstat.gov.ru/classification"


def _decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("Не удалось определить кодировку файла ОКПД2")


def parse_okpd2_csv(raw: bytes) -> list[tuple[str, str]]:
    if not raw or len(raw) > 10 * 1024 * 1024:
        raise ValueError("Файл пуст или превышает 10 МБ")
    content = _decode(raw)
    try:
        dialect = csv.Sniffer().sniff(content[:8192], delimiters=";,\t")
    except csv.Error:
        dialect = csv.excel
    parsed: dict[str, str] = {}
    for row in csv.reader(io.StringIO(content), dialect):
        values = [str(value or "").strip().strip('"') for value in row]
        code_index = next((i for i, value in enumerate(values) if CODE_RE.fullmatch(value)), None)
        if code_index is None:
            continue
        code = values[code_index]
        name = next(
            (value for value in values[code_index + 1:] if value and not CODE_RE.fullmatch(value)),
            "",
        )
        if not name:
            name = next(
                (value for value in reversed(values[:code_index]) if value and not CODE_RE.fullmatch(value)),
                "",
            )
        if name:
            parsed[code] = name[:1000]
    if not parsed:
        raise ValueError("В CSV не найдены пары «код — наименование» ОКПД2")
    return sorted(parsed.items())


def _parent(code: str) -> str | None:
    return code.rsplit(".", 1)[0] if "." in code else None


def import_okpd2_rows(
    db: Session,
    rows: list[tuple[str, str]],
    *,
    content_sha256: str,
    source_version: str | None = None,
    source_updated: date | None = None,
    source_url: str = SOURCE_URL,
    full_snapshot: bool = True,
) -> int:
    if not rows:
        raise ValueError("Каталог ОКПД2 пуст")
    codes = [code for code, _ in rows]
    if len(codes) != len(set(codes)):
        raise ValueError("Каталог ОКПД2 содержит повторяющиеся коды")
    for code, name in rows:
        if not CODE_RE.fullmatch(code) or not name.strip():
            raise ValueError("Каталог содержит некорректный код или пустое наименование")

    try:
        ordered = sorted(rows, key=lambda item: (item[0].count("."), item[0]))
        code_set = set(codes)
        for code, name in ordered:
            parent = _parent(code)
            if parent and parent not in code_set and db.get(Okpd2Code, parent) is None:
                parent = None
            statement = insert(Okpd2Code).values({
                "code": code,
                "name": name,
                "parent_code": parent,
                "level": code.count(".") + 1,
                "is_active": True,
                "source_version": source_version,
            })
            db.execute(statement.on_conflict_do_update(
                index_elements=[Okpd2Code.code],
                set_={
                    "name": statement.excluded.name,
                    "parent_code": statement.excluded.parent_code,
                    "level": statement.excluded.level,
                    "is_active": True,
                    "source_version": source_version,
                },
            ))

        if full_snapshot:
            db.query(Okpd2Code).filter(Okpd2Code.code.notin_(codes)).update(
                {Okpd2Code.is_active: False}, synchronize_session=False
            )
        meta = db.get(Okpd2CatalogMeta, 1)
        if meta is None:
            meta = Okpd2CatalogMeta(
                id=1, source_name="Росстат", source_url=source_url,
                source_version=source_version, source_updated=source_updated,
                content_sha256=content_sha256, records=len(rows),
            )
            db.add(meta)
        else:
            meta.source_name = "Росстат"
            meta.source_url = source_url
            meta.source_version = source_version
            meta.source_updated = source_updated
            meta.content_sha256 = content_sha256
            meta.records = len(rows)
        db.commit()
        return len(rows)
    except Exception:
        db.rollback()
        raise



def parse_okpd2_xlsx(raw: bytes) -> list[tuple[str, str]]:
    if not raw or len(raw) > 10 * 1024 * 1024:
        raise ValueError("XLSX-файл пуст или превышает 10 МБ")
    try:
        workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception as exc:
        raise ValueError("Не удалось открыть XLSX-файл справочника ОКПД2") from exc
    parsed: dict[str, str] = {}
    try:
        for sheet in workbook.worksheets:
            for row in sheet.iter_rows(values_only=True):
                values = [str(value).strip() if value is not None else "" for value in row]
                code_index = next((i for i, value in enumerate(values) if CODE_RE.fullmatch(value)), None)
                if code_index is None:
                    continue
                code = values[code_index]
                name = next(
                    (value for value in values[code_index + 1:] if value and not CODE_RE.fullmatch(value)),
                    "",
                )
                if name:
                    parsed[code] = name[:1000]
    finally:
        workbook.close()
    if not parsed:
        raise ValueError("В XLSX не найдены пары «код — наименование» ОКПД2")
    return sorted(parsed.items())


def import_okpd2_xlsx_supplement(db: Session, raw: bytes, *, source_url: str = "https://business.rosstat.gov.ru/tzv/tools/", source_version: str = "ТЗВ-2026 · дополнительный справочник") -> int:
    rows = parse_okpd2_xlsx(raw)
    if len(rows) < 100:
        raise ValueError(f"В XLSX найдено слишком мало позиций для справочника: {len(rows)}")
    digest = hashlib.sha256(raw).hexdigest()
    return import_okpd2_rows(
        db,
        rows,
        content_sha256=digest,
        source_version=source_version,
        source_updated=None,
        source_url=source_url,
        full_snapshot=False,
    )


def import_okpd2_csv(db: Session, raw: bytes, *, source_version: str | None = None) -> int:
    rows = parse_okpd2_csv(raw)
    if len(rows) < 1000:
        raise ValueError(f"Каталог ОКПД2 выглядит неполным: найдено только {len(rows)} позиций")
    digest = hashlib.sha256(raw).hexdigest()
    version = source_version or "Росстат: полный классификатор"
    return import_okpd2_rows(db, rows, content_sha256=digest, source_version=version)


def catalog_metadata(db: Session) -> dict:
    meta = db.get(Okpd2CatalogMeta, 1)
    return {
        "source": meta.source_name if meta else "Росстат",
        "source_url": meta.source_url if meta else SOURCE_URL,
        "automatic_updates": False,
        "version": meta.source_version if meta else None,
        "source_updated": meta.source_updated.isoformat() if meta and meta.source_updated else None,
        "synced_at": meta.imported_at.isoformat() if meta else None,
        "records": db.query(func.count(Okpd2Code.code)).filter(Okpd2Code.is_active.is_(True)).scalar() or 0,
        "content_sha256": meta.content_sha256 if meta else None,
    }


class _RosstatDownloadLinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            self._href = dict(attrs).get("href")
            self._text = []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._href is not None:
            self.links.append((self._href, " ".join(self._text).strip()))
            self._href = None
            self._text = []


def sync_okpd2_tzv_supplement(db: Session) -> int:
    page_url = "https://business.rosstat.gov.ru/tzv/tools/"
    with httpx.Client(timeout=25.0, follow_redirects=True, headers={"User-Agent": "BMS official catalog sync/1.0"}) as client:
        page = client.get(page_url)
        page.raise_for_status()
        if page.url.host != "business.rosstat.gov.ru":
            raise ValueError("Страница каталога перенаправила запрос за пределы Росстата")
        parser = _RosstatDownloadLinkParser()
        parser.feed(page.text)
        candidates = [
            (urljoin(page_url, href), label)
            for href, label in parser.links
            if href and "справочник" in label.casefold() and "скачать" in label.casefold()
        ]
        if not candidates:
            raise ValueError("На официальной странице Росстата не найдена ссылка «Скачать справочник»")
        file_url, _ = candidates[0]
        parsed = urlparse(file_url)
        if parsed.scheme != "https" or parsed.hostname != "business.rosstat.gov.ru":
            raise ValueError("Ссылка на справочник ведёт за пределы официального домена Росстата")
        if not file_url.lower().split("?")[0].endswith(".xlsx"):
            raise ValueError("Росстат вернул ссылку не на XLSX-справочник")
        response = client.get(file_url)
        response.raise_for_status()
        if response.url.host != "business.rosstat.gov.ru":
            raise ValueError("Файл справочника перенаправил запрос за пределы Росстата")
        raw = response.content
        if len(raw) > 10 * 1024 * 1024:
            raise ValueError("Официальный XLSX-справочник превышает 10 МБ")
        year_match = re.search(r"ТЗВ[- ]?(20\d{2})", page.text, re.IGNORECASE)
        year = year_match.group(1) if year_match else "актуальная версия"
        return import_okpd2_xlsx_supplement(
            db,
            raw,
            source_url=file_url,
            source_version="ТЗВ-" + year + " · дополнительный справочник",
        )
