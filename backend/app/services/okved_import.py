import csv
import io
import logging
import re
from urllib.request import Request, urlopen

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.business import OkvedCode

logger = logging.getLogger(__name__)
SOURCE_URL = "https://rosstat.gov.ru/storage/mediabank/data-20261001T1110-structure-20180402T1704.csv"
CODE_RE = re.compile(r"^\\d{2}(?:\\.\\d{1,2}){0,3}$")


def _decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("Не удалось определить кодировку CSV")


def parse_okved_csv(raw: bytes) -> list[tuple[str, str]]:
    content = _decode(raw)
    sample = content[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\\t")
    except csv.Error:
        dialect = csv.excel
    rows = csv.reader(io.StringIO(content), dialect)
    parsed: dict[str, str] = {}
    for row in rows:
        values = [str(value or "").strip().strip('"') for value in row]
        code_index = next((i for i, value in enumerate(values) if CODE_RE.fullmatch(value)), None)
        if code_index is None:
            continue
        code = values[code_index]
        name = next((value for value in values[code_index + 1:] if value and not CODE_RE.fullmatch(value)), "")
        if not name:
            name = next((value for value in reversed(values[:code_index]) if value and not CODE_RE.fullmatch(value)), "")
        if name:
            parsed[code] = name[:500]
    if not parsed:
        raise ValueError("В CSV не найдены пары «код — наименование» ОКВЭД2")
    return list(parsed.items())


def import_okved_rows(db: Session, rows: list[tuple[str, str]]) -> int:
    if not rows:
        return 0
    statement = insert(OkvedCode).values([
        {"code": code, "name": name, "is_active": True} for code, name in rows
    ])
    statement = statement.on_conflict_do_update(
        index_elements=[OkvedCode.code],
        set_={"name": statement.excluded.name, "is_active": True},
    )
    result = db.execute(statement)
    db.commit()
    return result.rowcount or len(rows)


def import_okved_catalog(db: Session | None = None) -> int:
    own_session = db is None
    session = db or SessionLocal()
    try:
        existing = session.scalar(select(OkvedCode.code).limit(1))
        if existing:
            logger.info("ОКВЭД уже загружен; повторный импорт пропущен")
            return 0
        request = Request(SOURCE_URL, headers={"User-Agent": "BMS/1.0 (OKVED catalog sync)"})
        with urlopen(request, timeout=25) as response:
            raw = response.read()
        rows = parse_okved_csv(raw)
        count = import_okved_rows(session, rows)
        logger.info("Импортировано кодов ОКВЭД2 из Росстата: %s", count)
        return count
    except Exception:
        session.rollback()
        logger.exception("Не удалось импортировать справочник ОКВЭД2 из Росстата")
        raise
    finally:
        if own_session:
            session.close()
