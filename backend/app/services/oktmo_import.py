from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from datetime import date, datetime
from urllib.parse import urljoin, urlparse

import httpx
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.territory import Territory

CATALOG_PAGE = "https://rosstat.gov.ru/opendata/7708234640-oktmo"
OKATO_CATALOG_PAGE = "https://rosstat.gov.ru/opendata/7708234640-okato"
GITHUB_RAW_BASE = "https://raw.githubusercontent.com/wokeeuplikethis/bms/main/backend/data/"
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



def _display_region_name(value: str) -> str:
    name = re.sub(r"\\s+", " ", (value or "").strip())
    overrides = {
        "города федерального значения Санкт-Петербурга": "Санкт-Петербург",
        "города Москвы (столицы Российской Федерации города федерального значения)": "Москва",
        "города федерального значения Севастополя": "Севастополь",
        "Кемеровской области - Кузбасса": "Кемеровская область — Кузбасс",
        "Чувашской Республики - Чувашии": "Чувашская Республика — Чувашия",
        "Республики Адыгеи (Адыгеи)": "Республика Адыгея (Адыгея)",
        "Республики Башкортостан": "Республика Башкортостан",
        "Республики Бурятии": "Республика Бурятия",
        "Республики Дагестан": "Республика Дагестан",
        "Республики Ингушетии": "Республика Ингушетия",
        "Республики Крым": "Республика Крым",
        "Республики Алтай": "Республика Алтай",
        "Республики Калмыкии": "Республика Калмыкия",
        "Республики Карелии": "Республика Карелия",
        "Республики Коми": "Республика Коми",
        "Республики Марий Эл": "Республика Марий Эл",
        "Республики Мордовии": "Республика Мордовия",
        "Республики Северная Осетия-Алания": "Республика Северная Осетия — Алания",
        "Республики Татарстан (Татарстана)": "Республика Татарстан (Татарстан)",
        "Республики Тывы": "Республика Тыва",
        "Республики Хакасии": "Республика Хакасия",
        "Республики Саха (Якутия)": "Республика Саха (Якутия)",
    }
    if name in overrides:
        return overrides[name]
    if name.endswith("ского края"):
        return name[:-len("ского края")] + "ский край"
    if name.endswith("ской области"):
        return name[:-len("ской области")] + "ская область"
    if name.endswith("ского автономного округа"):
        return name[:-len("ского автономного округа")] + "ский автономный округ"
    if name.endswith("ской автономной области"):
        return name[:-len("ской автономной области")] + "ская автономная область"
    if name.endswith("ской Республики"):
        return name[:-len("ской Республики")] + "ская Республика"
    return name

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
        "муниципальные округа ", "муниципальные округа,", "муниципальные районы ", "городские округа ", "городские округа,",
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
                region_name = _display_region_name(name[len(prefix):].strip())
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

    # OKTMO uses the parent oblast's two-digit code for three autonomous
    # okrugs. Keep those federal subjects distinct using their official
    # second-level OKATO codes (11100, 71100, 71140).
    region_names["11"] = "Архангельская область (без Ненецкого АО)"
    region_names["71"] = "Тюменская область (без ХМАО и ЯНАО)"
    region_names.update({
        "11100": "Ненецкий автономный округ",
        "71100": "Ханты-Мансийский автономный округ — Югра",
        "71140": "Ямало-Ненецкий автономный округ",
    })

    parsed = []
    for item in municipality_rows.values():
        code = item["code"]
        if code.startswith("118"):
            item["region_code"] = "11100"
        elif code.startswith("718"):
            item["region_code"] = "71100"
        elif code.startswith("719"):
            item["region_code"] = "71140"
        item["region_name"] = region_names.get(item["region_code"], "")
        parsed.append(item)
    if not parsed:
        raise ValueError("В официальном файле не найдены записи муниципальных образований ОКТМО")
    return sorted(parsed, key=lambda item: item["code"])


def import_oktmo_rows(db: Session, rows: list[dict], source_url: str = CATALOG_PAGE) -> dict:
    from sqlalchemy.dialects.postgresql import insert

    region_names = {
        item["region_code"]: item["region_name"]
        for item in rows
        if item.get("region_name")
    }
    if len(rows) < MIN_MUNICIPALITIES:
        raise ValueError(f"Файл ОКТМО неполный: найдено только {len(rows)} муниципальных записей")
    if len(region_names) < MIN_REGIONS:
        raise ValueError(
            f"Файл ОКТМО неполный: распознано только {len(region_names)} регионов; "
            "обновление не применено, действующий справочник сохранён"
        )
    active_codes = {item["code"] for item in rows}
    active_region_codes = set(region_names)
    missing_region_names = sorted({item["region_code"] for item in rows} - active_region_codes)
    if missing_region_names:
        raise ValueError(
            "В файле ОКТМО отсутствуют названия для кодов регионов: "
            + ", ".join(missing_region_names[:10])
        )

    existing_regions = db.query(func.count(Territory.code)).filter(
        Territory.level == "region",
        Territory.code.in_(active_region_codes),
    ).scalar() or 0
    existing_municipalities = db.query(func.count(Territory.code)).filter(
        Territory.level == "municipality",
        Territory.code.in_(active_codes),
    ).scalar() or 0

    region_values = [
        {
            "code": code,
            "name": name,
            "level": "region",
            "parent_code": "RU",
            "source_name": "Росстат · ОКАТО" if code in {"11100", "71100", "71140"} else "Росстат · ОКТМО",
            "source_url": OKATO_CATALOG_PAGE if code in {"11100", "71100", "71140"} else source_url,
            "is_active": True,
        }
        for code, name in sorted(region_names.items())
    ]
    region_statement = insert(Territory).values(region_values)
    db.execute(region_statement.on_conflict_do_update(
        index_elements=[Territory.code],
        set_={
            "name": region_statement.excluded.name,
            "level": "region",
            "parent_code": "RU",
            "source_name": region_statement.excluded.source_name,
            "source_url": region_statement.excluded.source_url,
            "is_active": True,
            "updated_at": func.now(),
        },
        where=or_(
            Territory.name.is_distinct_from(region_statement.excluded.name),
            Territory.level != "region",
            Territory.parent_code.is_distinct_from("RU"),
            Territory.source_name.is_distinct_from(region_statement.excluded.source_name),
            Territory.source_url.is_distinct_from(region_statement.excluded.source_url),
            Territory.is_active.is_(False),
        ),
    ))
    db.flush()

    municipality_values = [
        {
            "code": item["code"],
            "name": item["name"],
            "level": "municipality",
            "parent_code": item["region_code"],
            "source_name": "Росстат · ОКТМО",
            "source_url": source_url,
            "is_active": True,
        }
        for item in rows
    ]
    # Keep batches below PostgreSQL's bind-parameter limit.
    for offset in range(0, len(municipality_values), 1000):
        batch = municipality_values[offset:offset + 1000]
        statement = insert(Territory).values(batch)
        db.execute(statement.on_conflict_do_update(
            index_elements=[Territory.code],
            set_={
                "name": statement.excluded.name,
                "level": "municipality",
                "parent_code": statement.excluded.parent_code,
                "source_name": "Росстат · ОКТМО",
                "source_url": source_url,
                "is_active": True,
                "updated_at": func.now(),
            },
            where=or_(
                Territory.name.is_distinct_from(statement.excluded.name),
                Territory.level != "municipality",
                Territory.parent_code.is_distinct_from(statement.excluded.parent_code),
                Territory.source_name.is_distinct_from("Росстат · ОКТМО"),
                Territory.source_url.is_distinct_from(source_url),
                Territory.is_active.is_(False),
            ),
        ))

    # Deactivate entries removed from a validated full snapshot; never delete
    # them, because business profiles and historical documents may reference them.
    db.query(Territory).filter(
        Territory.level == "region",
        Territory.is_active.is_(True),
        Territory.code.notin_(active_region_codes),
    ).update(
        {"is_active": False, "updated_at": func.now()},
        synchronize_session=False,
    )
    db.query(Territory).filter(
        Territory.level == "municipality",
        Territory.is_active.is_(True),
        Territory.code.notin_(active_codes),
    ).update(
        {"is_active": False, "updated_at": func.now()},
        synchronize_session=False,
    )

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
        "regions_created": max(0, len(region_names) - int(existing_regions)),
        "municipalities_created": max(0, len(active_codes) - int(existing_municipalities)),
        "updated": int(existing_regions) + int(existing_municipalities),
        "total_regions": counts.get("region", 0),
        "total_municipalities": counts.get("municipality", 0),
        "source_url": source_url,
        "content_sha256": hashlib.sha256(
            "\n".join(f"{row['code']}:{row['name']}" for row in sorted(rows, key=lambda x: x["code"])).encode("utf-8")
        ).hexdigest(),
    }


def _parse_normalized_catalog(payload: bytes) -> list[dict]:
    if not payload or len(payload) > MAX_CATALOG_BYTES:
        raise ValueError("Проверенный справочник ОКТМО пуст или превышает 30 МБ")
    try:
        decoded = payload.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("Проверенный справочник ОКТМО имеет неверную кодировку") from exc
    reader = csv.DictReader(io.StringIO(decoded), delimiter=";")
    required = {"code", "name", "region_code", "region_name"}
    if not required.issubset(set(reader.fieldnames or [])):
        raise ValueError("Локальный справочник ОКТМО имеет неизвестный формат")
    rows = [{
        "code": row["code"],
        "name": row["name"],
        "region_code": row["region_code"],
        "region_name": row["region_name"],
    } for row in reader]
    if len(rows) < MIN_MUNICIPALITIES:
        raise ValueError("Проверенный справочник ОКТМО содержит слишком мало муниципальных записей")
    if len({row["region_code"] for row in rows}) < MIN_REGIONS:
        raise ValueError("Проверенный справочник ОКТМО содержит слишком мало регионов")
    if len({row["code"] for row in rows}) != len(rows):
        raise ValueError("Проверенный справочник ОКТМО содержит повторяющиеся коды")
    if any(not row["name"] or not row["region_name"] for row in rows):
        raise ValueError("В справочнике ОКТМО есть записи без наименования")
    return rows


def import_bundled_territory_catalog(db: Session) -> dict:
    from pathlib import Path

    catalog_path = Path(__file__).resolve().parents[2] / "data" / "oktmo.csv"
    if not catalog_path.is_file():
        raise ValueError("Проверенная версия ОКТМО ещё не включена в сборку приложения")
    rows = _parse_normalized_catalog(catalog_path.read_bytes())
    return import_oktmo_rows(db, rows, CATALOG_PAGE)


def sync_territory_catalog_from_github(db: Session) -> dict:
    headers = {"User-Agent": USER_AGENT, "Accept": "text/csv,application/json"}
    with httpx.Client(
        timeout=httpx.Timeout(30.0, connect=10.0),
        follow_redirects=True,
        trust_env=False,
        headers=headers,
    ) as client:
        csv_response = client.get(GITHUB_RAW_BASE + "oktmo.csv")
        csv_response.raise_for_status()
        manifest_response = client.get(GITHUB_RAW_BASE + "oktmo-source.json")
        manifest_response.raise_for_status()

    payload = csv_response.content
    manifest = json.loads(manifest_response.content)
    digest = hashlib.sha256(payload).hexdigest()
    if digest != manifest.get("sha256"):
        raise ValueError("Контрольная сумма справочника ОКТМО не совпала; обновление отменено")
    rows = _parse_normalized_catalog(payload)
    if len(rows) != int(manifest.get("records", -1)):
        raise ValueError("Число записей не совпало с манифестом ОКТМО; обновление отменено")
    region_count = len({row["region_code"] for row in rows})
    if region_count != int(manifest.get("regions", -1)):
        raise ValueError("Число регионов не совпало с манифестом ОКТМО; обновление отменено")
    result = import_oktmo_rows(db, rows, CATALOG_PAGE)
    result["source_file"] = manifest.get("source_file")
    result["source_updated"] = manifest.get("source_updated")
    result["manifest_sha256"] = digest
    return result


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
