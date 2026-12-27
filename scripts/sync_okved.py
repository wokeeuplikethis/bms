#!/usr/bin/env python3
"""Fetch the current official Rosstat OKVED2 CSV and update the versioned app catalog."""
import csv
import hashlib
import io
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

PAGE_URL = "https://rosstat.gov.ru/opendata/7708234640-okvedva"
BASE_URL = "https://rosstat.gov.ru/storage/mediabank/"
ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "backend" / "data"
CSV_PATH = DATA_DIR / "okved.csv"
MANIFEST_PATH = DATA_DIR / "okved-source.json"
FILE_RE = re.compile(r"data-(\d{8}T\d{4})-structure-20180402T1704\.csv")
CODE_RE = re.compile(r"^\d{2}(?:\.\d{1,2}){0,3}$")
# Bootstrap file supplied from the Rosstat dataset; it is used only if the page
# does not expose a resource link. Newer versions discovered on the page win.
BOOTSTRAP_FILE = "data-20261201T0012-structure-20180402T1704.csv"


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "BMS-OKVED-Sync/1.0"})
    with urllib.request.urlopen(request, timeout=45) as response:
        if response.status != 200:
            raise RuntimeError(f"Источник вернул HTTP {response.status}")
        return response.read()


def parse_rows(raw: bytes) -> list[tuple[str, str]]:
    text = None
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            pass
    if text is None:
        raise ValueError("Неизвестная кодировка CSV Росстата")

    # Росстат публикует этот файл с разделителем ';'. Не использовать Sniffer:
    # запятые внутри названий деятельности иначе ошибочно определяются как разделитель.
    records: dict[str, str] = {}
    for row in csv.reader(io.StringIO(text), delimiter=";"):
        if len(row) < 3:
            continue
        code = str(row[1] or "").strip().strip('"')
        name = str(row[2] or "").strip().strip('"')
        if CODE_RE.fullmatch(code) and name:
            records[code] = name[:500]

    rows = sorted(records.items())
    if len(rows) < 1000:
        raise ValueError(
            f"Проверка полноты не пройдена: найдено {len(rows)} кодов, ожидалось не менее 1000"
        )
    return rows


def main() -> None:
    page = fetch(PAGE_URL).decode("utf-8", errors="replace")
    matches = FILE_RE.findall(page)
    candidates = matches + [FILE_RE.fullmatch(BOOTSTRAP_FILE).group(1)]
    latest_stamp = max(candidates)
    filename = f"data-{latest_stamp}-structure-20180402T1704.csv"

    old_manifest = {}
    if MANIFEST_PATH.exists():
        try:
            old_manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            old_manifest = {}
    old_match = FILE_RE.fullmatch(old_manifest.get("source_file", ""))
    old_stamp = old_match.group(1) if old_match else ""
    if old_stamp and latest_stamp <= old_stamp and CSV_PATH.exists():
        print(
            f"Текущая версия каталога не старее версии на странице Росстата: "
            f"{old_manifest.get('source_file')}; откат пропущен."
        )
        return
    if old_manifest.get("source_file") == filename and CSV_PATH.exists():
        print(f"Каталог актуален: {filename}; изменений нет.")
        return

    if not matches:
        print(
            "На странице Росстата не обнаружена ссылка на CSV; "
            f"используется проверенный bootstrap-ресурс {filename}."
        )
    raw = fetch(BASE_URL + filename)
    rows = parse_rows(raw)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    normalized = io.StringIO(newline="")
    writer = csv.writer(normalized, lineterminator="\n")
    writer.writerow(["code", "name"])
    writer.writerows(rows)
    normalized_bytes = normalized.getvalue().encode("utf-8")
    CSV_PATH.write_bytes(normalized_bytes)
    manifest = {
        "source": PAGE_URL,
        "source_file": filename,
        "source_updated": f"{latest_stamp[:4]}-{latest_stamp[4:6]}-{latest_stamp[6:8]}",
        "synced_at": datetime.now(timezone.utc).isoformat(),
        "records": len(rows),
        "sha256": hashlib.sha256(normalized_bytes).hexdigest(),
    }
    MANIFEST_PATH.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"Обновлён каталог {filename}: {len(rows)} кодов; "
        f"SHA-256 {manifest['sha256']}"
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Ошибка синхронизации ОКВЭД: {exc}", file=sys.stderr)
        raise
