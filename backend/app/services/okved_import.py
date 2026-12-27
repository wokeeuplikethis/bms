import csv
import io
import logging
import re
from urllib.request import Request, urlopen

from sqlalchemy import select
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
    raise ValueError("Не удалось определить кодировку файла Росстата")

def _extract_rows(content: str) -> list[tuple[str, str]]:
    sample = content[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(content), dialect=dialect)
    if not reader.fieldnames:
        raise ValueError("В CSV Росстата отсутствует строка заголовков")

    fields = list(reader.fieldnames)
    code_field = next((f for f in fields if "код" in f.lower()), None)
    name_field = next((f for f in fields if any(x in f.lower() for x in ("наимен", "назван", "вид деятельности"))), None)
    result: dict[str, str] = {}
    for row in reader:
        code = (row.get(code_field, "") if code_field else "").strip()
        name = (row.get(name_field, "") if name_field else "").strip()
        if not CODE_RE.fullmatch(code):
            values = [str(value or "").strip() for value in row.values()]
            code = next((value for value in values if CODE_RE.fullmatch(value)), "")
            name = next((value for value in values if value and value != code and not CODE_RE.fullmatch(value)), "")
        if CODE_RE.fullmatch(code) and name:
            result[code] = name
    if not result:
        raise ValueError("Не удалось распознать пары «код — наименование» в CSV Росстата")
    return list(result.items())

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
        rows = _extract_rows(_decode(raw))
        session.add_all([OkvedCode(code=code, name=name, is_active=True) for code, name in rows])
        session.commit()
        logger.info("Импортировано кодов ОКВЭД2 из Росстата: %s", len(rows))
        return len(rows)
    except Exception:
        session.rollback()
        logger.exception("Не удалось импортировать справочник ОКВЭД2 из Росстата")
        raise
    finally:
        if own_session:
            session.close()
