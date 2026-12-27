from __future__ import annotations

import re
from difflib import SequenceMatcher


ARTICLE_RE = re.compile(
    r"(?im)^\\s*Статья\\s+(?P<number>\\d+(?:\\.\\d+)*)\\.?\\s*(?P<title>[^\\n]*)"
)
PART_RE = re.compile(r"(?m)^\\s*(?P<number>\\d{1,3})\\.\\s+(?=[А-ЯЁA-Z])")


def split_legal_text(text: str) -> list[dict]:
    """Split a plain-text legal act into article/part chunks without inventing legal metadata."""
    normalized = text.replace("\\r\\n", "\\n").replace("\\r", "\\n")
    matches = list(ARTICLE_RE.finditer(normalized))
    if not matches:
        body = normalized.strip()
        return [{
            "section_path": "document:body",
            "article_number": None,
            "part_number": None,
            "heading": None,
            "content": body,
            "ordinal": 0,
        }] if body else []

    chunks: list[dict] = []
    for article_index, match in enumerate(matches):
        article_number = match.group("number")
        article_end = matches[article_index + 1].start() if article_index + 1 < len(matches) else len(normalized)
        article_body = normalized[match.end():article_end].strip()
        heading = match.group("title").strip() or None
        parts = list(PART_RE.finditer(article_body))
        if not parts:
            if article_body:
                chunks.append({
                    "section_path": f"article:{article_number}",
                    "article_number": article_number,
                    "part_number": None,
                    "heading": heading,
                    "content": article_body,
                    "ordinal": len(chunks),
                })
            continue

        prefix = article_body[:parts[0].start()].strip()
        if prefix:
            chunks.append({
                "section_path": f"article:{article_number}:intro",
                "article_number": article_number,
                "part_number": None,
                "heading": heading,
                "content": prefix,
                "ordinal": len(chunks),
            })
        for part_index, part in enumerate(parts):
            part_end = parts[part_index + 1].start() if part_index + 1 < len(parts) else len(article_body)
            content = article_body[part.end():part_end].strip()
            if not content:
                continue
            part_number = part.group("number")
            chunks.append({
                "section_path": f"article:{article_number}:part:{part_number}",
                "article_number": article_number,
                "part_number": part_number,
                "heading": heading,
                "content": content,
                "ordinal": len(chunks),
            })
    return chunks


def diff_legal_sections(previous: list[dict], current: list[dict]) -> list[dict]:
    """Compare two structural snapshots. Results are mechanical diffs, not legal conclusions."""
    old = {item["section_path"]: item for item in previous}
    new = {item["section_path"]: item for item in current}
    changes: list[dict] = []

    for section_path in sorted(new.keys() - old.keys()):
        item = new[section_path]
        changes.append({
            "section_path": section_path,
            "change_type": "added",
            "before_text": None,
            "after_text": item["content"],
            "summary": f"Добавлена новая структурная единица: {section_path}.",
        })
    for section_path in sorted(old.keys() - new.keys()):
        item = old[section_path]
        changes.append({
            "section_path": section_path,
            "change_type": "repealed",
            "before_text": item["content"],
            "after_text": None,
            "summary": f"Структурная единица отсутствует в новой редакции: {section_path}. Требуется юридическая проверка отмены.",
        })
    for section_path in sorted(old.keys() & new.keys()):
        before = old[section_path]["content"].strip()
        after = new[section_path]["content"].strip()
        if before == after:
            continue
        similarity = SequenceMatcher(a=before, b=after, autojunk=False).ratio()
        changes.append({
            "section_path": section_path,
            "change_type": "amended",
            "before_text": before,
            "after_text": after,
            "summary": f"Изменён текст структурной единицы {section_path} (сходство редакций: {similarity:.0%}).",
        })
    return changes
