import csv
import io
import json
import logging
import re
from pathlib import Path

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.business import BusinessOkved, OkvedCode

logger = logging.getLogger(__name__)
CODE_RE = re.compile(r"^\\d{2}(?:\\.\\d{1,2}){0,3}$")
DATA_DIR = Path(__file__).resolve().parents[2] / "data"
CATALOG_PATH = DATA_DIR / "okved.csv"
MANIFEST_PATH = DATA_DIR / "okved-source.json"


def _decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("Не удалось определить кодировку CSV")


def parse_okved_csv(raw: bytes) -> list[tuple[str, str]]:
    content = _decode(raw)
    try:
        dialect = csv.Sniffer().sniff(content[:8192], delimiters=";,\\t")
    except csv.Error:
        dialect = csv.excel
    parsed: dict[str, str] = {}
    for row in csv.reader(io.StringIO(content), dialect):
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
    return sorted(parsed.items())


def import_okved_rows(db: Session, rows: list[tuple[str, str]]) -> int:
    """Apply an authoritative catalog snapshot without deleting business-code links.

    Codes missing from the new snapshot are retained and marked inactive. Their
    business_okved rows remain untouched, so historical associations stay intact.
    """
    if not rows:
        raise ValueError("Каталог ОКВЭД пуст")

    codes = [code for code, _ in rows]
    if len(codes) != len(set(codes)):
        raise ValueError("Каталог содержит повторяющиеся коды ОКВЭД")

    try:
        links_before = db.query(func.count(BusinessOkved.business_id)).scalar() or 0

        statement = insert(OkvedCode).values([
            {"code": code, "name": name, "is_active": True} for code, name in rows
        ])
        statement = statement.on_conflict_do_update(
            index_elements=[OkvedCode.code],
            set_={"name": statement.excluded.name, "is_active": True},
        )
        db.execute(statement)

        # Do not delete obsolete codes: existing business_okved rows reference them.
        # Marking them inactive hides them from new selections but preserves history.
        db.query(OkvedCode).filter(
            OkvedCode.code.notin_(codes)
        ).update(
            {OkvedCode.is_active: False},
            synchronize_session=False,
        )

        db.flush()
        links_after = db.query(func.count(BusinessOkved.business_id)).scalar() or 0
        if links_after != links_before:
            raise RuntimeError(
                "Количество связей бизнеса с ОКВЭД изменилось во время импорта; "
                "обновление отменено"
            )

        db.commit()
        return len(rows)
    except Exception:
        db.rollback()
        raise


def import_bundled_catalog(db: Session | None = None) -> int:
    if not CATALOG_PATH.is_file():
        logger.info("В поставке BMS пока нет локального каталога ОКВЭД; импорт пропущен")
        return 0
    own_session = db is None
    session = db or SessionLocal()
    try:
        rows = parse_okved_csv(CATALOG_PATH.read_bytes())
        if len(rows) < 1000:
            raise ValueError(f"Каталог ОКВЭД выглядит неполным: найдено только {len(rows)} кодов")
        count = import_okved_rows(session, rows)
        logger.info("Каталог ОКВЭД из проверенной поставки обновлён: %s кодов", count)
        return count
    except Exception:
        session.rollback()
        logger.exception("Не удалось применить локальный каталог ОКВЭД")
        raise
    finally:
        if own_session:
            session.close()


def catalog_metadata() -> dict:
    if not MANIFEST_PATH.is_file():
        return {"source": "Росстат", "automatic_updates": True, "version": None, "synced_at": None}
    try:
        metadata = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        return {
            "source": "Росстат",
            "automatic_updates": True,
            "version": metadata.get("source_file"),
            "synced_at": metadata.get("synced_at"),
            "source_updated": metadata.get("source_updated"),
        }
    except (OSError, ValueError, TypeError):
        logger.exception("Не удалось прочитать метаданные каталога ОКВЭД")
        return {"source": "Росстат", "automatic_updates": True, "version": None, "synced_at": None}
