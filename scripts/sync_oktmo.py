#!/usr/bin/env python3
"""Fetch, validate and normalize the current official Rosstat OKTMO snapshot."""
import csv
import hashlib
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.oktmo_import import MIN_MUNICIPALITIES, MIN_REGIONS, parse_oktmo_csv  # noqa: E402

PAGE_URL = "https://rosstat.gov.ru/opendata/7708234640-oktmo"
DATA_DIR = ROOT / "backend" / "data"
CSV_PATH = DATA_DIR / "oktmo.csv"
MANIFEST_PATH = DATA_DIR / "oktmo-source.json"
FILE_RE = re.compile(r"data-(\d{8}T\d{4})-structure-[^\s\"'<>]+?\.csv", re.IGNORECASE)
BOOTSTRAP_FILE = "data-20261001T1110-structure-20260210T1102.csv"
USER_AGENT = "BMS-OKTMO-Sync/1.0"
PARSER_VERSION = 3


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        if response.status != 200:
            raise RuntimeError(f"Источник Росстата вернул HTTP {response.status}")
        raw = response.read(30 * 1024 * 1024 + 1)
    if len(raw) > 30 * 1024 * 1024:
        raise ValueError("CSV ОКТМО превышает допустимый размер 30 МБ")
    return raw


def main() -> None:
    page = fetch(PAGE_URL).decode("utf-8", errors="replace")
    matches = FILE_RE.findall(page)
    bootstrap_match = FILE_RE.search(BOOTSTRAP_FILE)
    candidates = matches + ([bootstrap_match.group(1)] if bootstrap_match else [])
    if not candidates:
        raise ValueError("На странице Росстата не найдена версия CSV ОКТМО")
    latest_stamp = max(candidates)
    filename_match = next(
        (match.group(0) for match in FILE_RE.finditer(page) if match.group(1) == latest_stamp),
        BOOTSTRAP_FILE,
    )
    if latest_stamp == bootstrap_match.group(1) and not matches:
        filename = BOOTSTRAP_FILE
    else:
        filename = filename_match

    old_manifest = {}
    if MANIFEST_PATH.exists():
        try:
            old_manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            old_manifest = {}
    old_stamp_match = FILE_RE.search(old_manifest.get("source_file", ""))
    old_stamp = old_stamp_match.group(1) if old_stamp_match else ""
    if old_stamp and latest_stamp <= old_stamp and CSV_PATH.exists() and old_manifest.get("parser_version") == PARSER_VERSION:
        print(f"ОКТМО уже актуален: {old_manifest.get('source_file')}; изменений нет.")
        return

    data_url = f"{PAGE_URL}/{filename}"
    raw = fetch(data_url)
    try:
        rows = parse_oktmo_csv(raw)
    except ValueError:
        decoded = None
        for encoding in ("utf-8-sig", "cp1251"):
            try:
                decoded = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if decoded is not None:
            print("Структура CSV Росстата (первые строки):")
            for line in decoded.splitlines()[:8]:
                print(repr(line[:500]))
        raise
    region_codes = {row["region_code"] for row in rows}
    region_names = {row["region_code"]: row["region_name"] for row in rows if row["region_name"]}
    if len(rows) < MIN_MUNICIPALITIES:
        raise ValueError(f"Неполный ОКТМО: только {len(rows)} муниципальных записей")
    if len(region_names) < MIN_REGIONS or region_codes != set(region_names):
        raise ValueError(
            f"Неполный ОКТМО: распознано {len(region_names)} регионов "
            f"из {len(region_codes)}; предыдущая версия останется без изменений"
        )

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    normalized = __import__("io").StringIO(newline="")
    writer = csv.writer(normalized, delimiter=";", lineterminator="\n")
    writer.writerow(["code", "name", "region_code", "region_name"])
    for row in sorted(rows, key=lambda item: item["code"]):
        writer.writerow([row["code"], row["name"], row["region_code"], row["region_name"]])
    payload = normalized.getvalue().encode("utf-8")
    manifest = {
        "source": PAGE_URL,
        "parser_version": PARSER_VERSION,
        "source_file": filename,
        "source_updated": f"{latest_stamp[:4]}-{latest_stamp[4:6]}-{latest_stamp[6:8]}",
        "synced_at": datetime.now(timezone.utc).isoformat(),
        "records": len(rows),
        "regions": len(region_names),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }
    CSV_PATH.write_bytes(payload)
    MANIFEST_PATH.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"Обновлён ОКТМО {filename}: {len(region_names)} регионов, "
        f"{len(rows)} муниципалитетов; SHA-256 {manifest['sha256']}"
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Ошибка синхронизации ОКТМО: {exc}", file=sys.stderr)
        raise
