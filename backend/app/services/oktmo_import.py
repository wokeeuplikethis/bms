from __future__ import annotations

import csv
import hashlib
import io
import re
from datetime import date, datetime
from urllib.parse import urljoin, urlparse

import httpx
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.territory import Territory

CATALOG_PAGE = "https://rosstat.gov.ru/opendata/7708234640-oktmo"
USER_AGENT = "BMS/1.0 (territory catalog; official Rosstat open data)"
MAX_CATALOG_BYTES = 30 * 1024 * 1024
MIN_MUNICIPALITIES = 1000
MIN_REGIONS = 70


def _header(value: str) -> str:
    return re.sub(r"[^a-zа-я0-9]+", "", (value or "").casefold().replace("ё", "е"))


def _column(headers: list[str], aliases: set[str]) -> str | None:
    normalized = {_header(item): item for item in headers}
    for alias in aliases:
        key = _header(alias)
        if key in normalized:
            return normalized[key]
    return None


def _digits(value: str | None) -> str:
    return re.sub(r"\D", "", (value or "").strip())


def _parse_date(value: str | None) -> date | None:
    value = (value or "").strip()
    if not value:
        return None
    for candidate in (value[:10], value[:10].replace(".", "-")):
        try:
            return date.fromisoformat(candidate)
        except ValueError:
            pass
    for fmt in ("%d.%m.%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    return None


def parse_oktmo_csv(payload: bytes) -> list[dict]:
    if not payload or len(payload) > MAX_CATALOG_BYTES:
        raise ValueError("Файл ОКТМО пуст или превышает 30 МБ")
    decoded = None
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            decoded = payload.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if decoded is None:
        raise ValueError("Не удалось определить кодировку официального файла ОКТМО")

    # Росстат publishes the OKTMO classifier as a headerless, semicolon-separated
    # table. The first four columns are code components, column 6 is the section
    # (1 = municipal formations, 2 = settlements), and column 7 is the name.
    records = list(csv.reader(io.StringIO(decoded), delimiter=";"))
    if not records:
        raise ValueError("Файл ОКТМО не содержит строк")

    # Also accept the normalized/header-based format used by test fixtures and
    # potential future Rosstat exports.
    headers = records[0]
    code_col = _column(headers, {
        "oktmo", "код октмо", "код по октмо", "код октмо муниципального образования",
    })
    name_col = _column(headers, {
        "municipality", "наименование муниципального образования", "муниципальное образование",
        "name", "наименование", "наименование объекта",
    })
    if code_col and name_col:
        reader = csv.DictReader(io.StringIO(decoded), delimiter=";")
        region_name_col = _column(headers, {
            "region", "субъект рф", "наименование субъекта рф",
            "наименование субъекта российской федерации", "region name",
        })
        region_code_col = _column(headers, {
            "region_code", "federal_subject_code", "код субъекта рф",
            "код субъекта российской федерации", "код региона", "region code",
        })
        start_col = _column(headers, {
            "дата начала действия", "дата включения записи", "дата введения",
            "дата начала", "odate_start", "date start",
        })
        end_col = _column(headers, {
            "odate_end", "дата окончания действия", "дата исключения записи",
            "дата отмены", "дата окончания", "date end",
        })
        today = date.today()
        parsed: dict[str, dict] = {}
        for row in reader:
            code = _digits(row.get(code_col))
            name = re.sub(r"\s+", " ", (row.get(name_col) or "").strip())
            if len(code) != 8 or not name:
                continue
            start_date = _parse_date(row.get(start_col)) if start_col else None
            end_date = _parse_date(row.get(end_col)) if end_col else None
            if start_date and start_date > today:
                continue
            if end_date and end_date < today:
                continue
            region_code = _digits(row.get(region_code_col)) if region_code_col else code[:2]
            region_name = re.sub(r"\s+", " ", (row.get(region_name_col) or "").strip()) if region_name_col else ""
            if len(region_code) < 2:
                region_code = code[:2]
            parsed[code] = {
                "code": code, "name": name, "region_code": region_code[:2],
                "region_name": region_name,
            }
        if parsed:
            return list(parsed.values())

    region_names: dict[str, str] = {}
    municipality_rows: dict[str, dict] = {}
    category_prefixes = (
        "муниципальные округа ", "муниципальные районы ", "городские округа ",
        "внутригородские муниципальные образования ", "сельские поселения ",
        "городские поселения ", "муниципальные образования ",
    )
    for row in records:
        if len(row) < 7:
            continue
        parts = [_digits(row[index]) for index in range(4)]
        region_code, group_code, subgroup_code, settlement_code = parts
        section = _digits(row[5])
        name = re.sub(r"\s+", " ", (row[6] or "").strip())
        if len(region_code) != 2 or section != "1" or not name:
            continue

        if group_code == "000" and subgroup_code == "000" and settlement_code == "000":
            prefix = "Муниципальные образования "
            if name.casefold().startswith(prefix.casefold()):
                region_name = name[len(prefix):].strip()
                if region_name:
                    region_names[region_code] = region_name
            continue

        code = region_code + group_code.zfill(3) + subgroup_code.zfill(3)
        if len(code) != 8 or settlement_code != "000":
            continue
        normalized_name = name.lstrip("-–— ").strip()
        folded_name = normalized_name.casefold()
        if normalized_name.endswith("/") or folded_name.startswith(category_prefixes):
            continue
        if not any(ch.isalpha() for ch in normalized_name):
            continue
        municipality_rows[code] = {
            "code": code,
            "name": normalized_name,
            "region_code": region_code,
        }

    parsed = []
    for item in municipality_rows.values():
        item["region_name"] = region_names.get(item["region_code"], "")
        parsed.append(item)
    if not parsed:
        raise ValueError("В официальном файле не найдены записи муниципальных образований ОКТМО")
    return sorted(parsed, key=lambda item: item["code"])


def import_oktmo_rows(db: Session, rows: list[dict], source_url: str = CATALOG_PAGE) -> dict:
    region_names = {}
    for item in rows:
        if item.get("region_name"):
            region_names[item["region_code"]] = item["region_name"]

    if len(rows) < MIN_MUNICIPALITIES:
        raise ValueError(f"Файл ОКТМО неполный: найдено только {len(rows)} муниципальных записей")
    if len(region_names) < MIN_REGIONS:
        raise ValueError(
            f"Файл ОКТМО неполный: распознано только {len(region_names)} регионов; "
            "обновление не применено, действующий справочник сохранён"
        )
    missing_region_names = sorted({item["region_code"] for item in rows} - set(region_names))
    if missing_region_names:
        raise ValueError(
            "В файле ОКТМО отсутствуют названия для кодов регионов: "
            + ", ".join(missing_region_names[:10])
        )

    active_codes = {item["code"] for item in rows}
    active_region_codes = set(region_names)
    regions_created = municipalities_created = updated = 0

    for code, name in region_names.items():
        region = db.get(Territory, code)
        if region is None:
            db.add(Territory(
                code=code, name=name, level="region", parent_code="RU",
                source_name="Росстат · ОКТМО", source_url=source_url, is_active=True,
            ))
            regions_created += 1
        else:
            if (region.name, region.level, region.parent_code, region.is_active) != (name, "region", "RU", True):
                updated += 1
            region.name = name
            region.level = "region"
            region.parent_code = "RU"
            region.source_name = "Росстат · ОКТМО"
            region.source_url = source_url
            region.is_active = True
    db.flush()

    for item in rows:
        territory = db.get(Territory, item["code"])
        if territory is None:
            db.add(Territory(
                code=item["code"], name=item["name"], level="municipality",
                parent_code=item["region_code"], source_name="Росстат · ОКТМО",
                source_url=source_url, is_active=True,
            ))
            municipalities_created += 1
        else:
            new_values = (item["name"], "municipality", item["region_code"], True)
            old_values = (territory.name, territory.level, territory.parent_code, territory.is_active)
            if old_values != new_values:
                updated += 1
            territory.name = item["name"]
            territory.level = "municipality"
            territory.parent_code = item["region_code"]
            territory.source_name = "Росстат · ОКТМО"
            territory.source_url = source_url
            territory.is_active = True

    # Deactivate entries removed from a validated full snapshot; never delete
    # them, because business profiles and historical documents may reference them.
    stale_regions = db.query(Territory).filter(
        Territory.level == "region", Territory.is_active.is_(True),
    ).all()
    for region in stale_regions:
        if region.code not in active_region_codes:
            region.is_active = False
    stale_municipalities = db.query(Territory).filter(
        Territory.level == "municipality", Territory.is_active.is_(True),
    ).all()
    for territory in stale_municipalities:
        if territory.code not in active_codes:
            territory.is_active = False

    db.flush()
    counts = {
        level: int(count)
        for level, count in db.query(Territory.level, func.count(Territory.code))
        .filter(Territory.is_active.is_(True))
        .group_by(Territory.level).all()
    }
    if counts.get("region", 0) < MIN_REGIONS or counts.get("municipality", 0) < MIN_MUNICIPALITIES:
        raise ValueError("Проверка полноты справочника не пройдена; изменения отменены")

    db.commit()
    return {
        "regions_created": regions_created,
        "municipalities_created": municipalities_created,
        "updated": updated,
        "total_regions": counts.get("region", 0),
        "total_municipalities": counts.get("municipality", 0),
        "source_url": source_url,
        "content_sha256": hashlib.sha256(
            "\n".join(f"{row['code']}:{row['name']}" for row in sorted(rows, key=lambda x: x["code"])).encode("utf-8")
        ).hexdigest(),
    }



def import_bundled_territory_catalog(db: Session) -> dict:
    from pathlib import Path

    catalog_path = Path(__file__).resolve().parents[2] / "data" / "oktmo.csv"
    if not catalog_path.is_file():
        raise ValueError("Проверенная версия ОКТМО ещё не включена в сборку приложения")
    with catalog_path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter=";")
        required = {"code", "name", "region_code", "region_name"}
        if not required.issubset(set(reader.fieldnames or [])):
            raise ValueError("Локальный справочник ОКТМО имеет неизвестный формат")
        rows = [{
            "code": row["code"],
            "name": row["name"],
            "region_code": row["region_code"],
            "region_name": row["region_name"],
        } for row in reader]
    return import_oktmo_rows(
        db, rows, "https://rosstat.gov.ru/opendata/7708234640-oktmo",
    )

def _get_rosstat_resource(client: httpx.Client, url: str) -> httpx.Response:
    current = url
    for _ in range(4):
        parsed = urlparse(current)
        if parsed.scheme != "https" or parsed.hostname not in {"rosstat.gov.ru", "www.rosstat.gov.ru"}:
            raise ValueError("Адрес ресурса ОКТМО не прошёл проверку домена")
        response = client.get(current, follow_redirects=False)
        if response.status_code in {301, 302, 303, 307, 308}:
            location = response.headers.get("location")
            if not location:
                raise ValueError("Росстат вернул перенаправление без адреса")
            current = urljoin(current, location)
            continue
        response.raise_for_status()
        return response
    raise ValueError("Слишком много перенаправлений при загрузке ОКТМО")


def sync_territory_catalog(db: Session) -> dict:
    headers = {"User-Agent": USER_AGENT, "Accept": "text/html,text/csv;q=0.9,*/*;q=0.8"}
    with httpx.Client(timeout=httpx.Timeout(45.0, connect=15.0), follow_redirects=False, trust_env=False, headers=headers) as client:
        page = _get_rosstat_resource(client, CATALOG_PAGE)
        match = re.search(r"""(?:href\s*=\s*["'])([^"']*data-[^"']+\.csv(?:\?[^"']*)?)""", page.text, re.IGNORECASE)
        if not match:
            raise ValueError("На странице Росстата не найдена ссылка на актуальный CSV ОКТМО")
        data_url = urljoin(str(page.url), match.group(1))
        parsed = urlparse(data_url)
        if parsed.scheme != "https" or parsed.hostname not in {"rosstat.gov.ru", "www.rosstat.gov.ru"}:
            raise ValueError("Ссылка на CSV ОКТМО не прошла проверку домена")
        response = _get_rosstat_resource(client, data_url)
        if len(response.content) > MAX_CATALOG_BYTES:
            raise ValueError("CSV ОКТМО превышает допустимый размер 30 МБ")
        rows = parse_oktmo_csv(response.content)
        return import_oktmo_rows(db, rows, data_url)
