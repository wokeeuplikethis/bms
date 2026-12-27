from __future__ import annotations

import csv
import io
import re
from datetime import date
from urllib.parse import urljoin, urlparse

import httpx
from sqlalchemy.orm import Session

from app.models.territory import Territory

CATALOG_PAGE = "https://rosstat.gov.ru/opendata/7708234640-oktmo"
USER_AGENT = "BMS/1.0 (territory catalog; official Rosstat open data)"
MAX_CATALOG_BYTES = 30 * 1024 * 1024
MIN_MUNICIPALITIES = 100


def _header(value: str) -> str:
    return re.sub(r"[^a-zа-я0-9]+", "", (value or "").casefold().replace("ё", "е"))


def _column(headers: list[str], aliases: set[str]) -> str | None:
    normalized = {_header(item): item for item in headers}
    for alias in aliases:
        key = _header(alias)
        if key in normalized:
            return normalized[key]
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

    sample = decoded[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t")
    except csv.Error:
        dialect = csv.excel
        if sample.count(";") > sample.count(","):
            dialect.delimiter = ";"
    reader = csv.DictReader(io.StringIO(decoded), dialect=dialect)
    headers = reader.fieldnames or []
    code_col = _column(headers, {"oktmo", "код октмо", "код по октмо", "oktmo code"})
    name_col = _column(headers, {"municipality", "наименование муниципального образования", "муниципальное образование", "name", "наименование"})
    region_name_col = _column(headers, {"region", "субъект рф", "наименование субъекта рф", "region name"})
    region_code_col = _column(headers, {"region_code", "federal_subject_code", "код субъекта рф", "код региона"})
    end_col = _column(headers, {"odate_end", "дата окончания действия", "дата окончания"})
    if not code_col or not name_col:
        raise ValueError("В файле ОКТМО не найдены обязательные столбцы кода и наименования")

    parsed = []
    seen = set()
    for row in reader:
        code = re.sub(r"\D", "", (row.get(code_col) or "").strip())
        name = re.sub(r"\s+", " ", (row.get(name_col) or "").strip())
        if len(code) != 8 or not name or code in seen:
            continue
        if end_col:
            end_value = (row.get(end_col) or "").strip()
            if end_value:
                try:
                    if date.fromisoformat(end_value[:10]) < date.today():
                        continue
                except ValueError:
                    # An unparseable end date is not used to deactivate a record.
                    pass
        region_code = re.sub(r"\D", "", (row.get(region_code_col) or "").strip()) if region_code_col else code[:2]
        region_name = re.sub(r"\s+", " ", (row.get(region_name_col) or "").strip()) if region_name_col else ""
        if len(region_code) < 2:
            continue
        seen.add(code)
        parsed.append({
            "code": code,
            "name": name,
            "region_code": region_code[:2],
            "region_name": region_name,
        })
    if not parsed:
        raise ValueError("В официальном файле не найдены действующие записи ОКТМО ожидаемого формата")
    return parsed


def import_oktmo_rows(db: Session, rows: list[dict], source_url: str = CATALOG_PAGE) -> dict:
    region_names = {}
    for item in rows:
        if item.get("region_name"):
            region_names[item["region_code"]] = item["region_name"]

    if len(rows) < MIN_MUNICIPALITIES:
        raise ValueError(f"Файл ОКТМО неполный: найдено только {len(rows)} муниципальных записей")

    regions_created = municipalities_created = updated = 0
    for code, name in region_names.items():
        region = db.get(Territory, code)
        if region is None:
            db.add(Territory(code=code, name=name, level="region", parent_code="RU", source_name="Росстат · ОКТМО", source_url=source_url, is_active=True))
            regions_created += 1
        else:
            region.name = name
            region.level = "region"
            region.parent_code = "RU"
            region.source_name = "Росстат · ОКТМО"
            region.source_url = source_url
            region.is_active = True
            updated += 1
    db.flush()

    for item in rows:
        if item["region_code"] not in region_names:
            continue
        territory = db.get(Territory, item["code"])
        if territory is None:
            db.add(Territory(
                code=item["code"], name=item["name"], level="municipality",
                parent_code=item["region_code"], source_name="Росстат · ОКТМО",
                source_url=source_url, is_active=True,
            ))
            municipalities_created += 1
        else:
            territory.name = item["name"]
            territory.level = "municipality"
            territory.parent_code = item["region_code"]
            territory.source_name = "Росстат · ОКТМО"
            territory.source_url = source_url
            territory.is_active = True
            updated += 1
    db.commit()
    return {
        "regions_created": regions_created,
        "municipalities_created": municipalities_created,
        "updated": updated,
        "total_municipalities": len(rows),
        "source_url": source_url,
    }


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
