from __future__ import annotations

import hashlib
import re
from collections import Counter
from datetime import date, timedelta
from uuid import UUID
from difflib import SequenceMatcher

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.legislation import LegalDocument
from app.models.legal_text import LegalDocumentVersion, LegalChunk, LegalChange


ARTICLE_RE = re.compile(
    r"(?im)^\s*Статья\s+(?P<number>\d+(?:\.\d+)*)\.?\s*(?P<title>[^\n]*)"
)
PART_RE = re.compile(r"(?m)^\s*(?P<number>\d{1,3})\.\s+(?=[А-ЯЁA-Z])")


def split_legal_text(text: str) -> list[dict]:
    """Split a plain-text legal act into article/part chunks without inventing legal metadata."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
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
    # Official consolidated pages may repeat article/part headings (for example,
    # when an appendix or editorial note is embedded in the same body). Preserve
    # every fragment while making the structural key deterministic and unique.
    occurrences: dict[str, int] = {}
    for item in chunks:
        base_path = item["section_path"]
        occurrences[base_path] = occurrences.get(base_path, 0) + 1
        if occurrences[base_path] > 1:
            item["section_path"] = f"{base_path}:occurrence:{occurrences[base_path]}"
    return chunks


def diff_legal_sections(previous: list[dict], current: list[dict]) -> list[dict]:
    """Compare snapshots and identify likely moved fragments; never label a move as a repeal/addition."""
    old = {item["section_path"]: item for item in previous}
    new = {item["section_path"]: item for item in current}
    changes: list[dict] = []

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

    old_unmatched = [(path, old[path]) for path in sorted(old.keys() - new.keys())]
    new_unmatched = [(path, new[path]) for path in sorted(new.keys() - old.keys())]
    new_tokens = []
    token_index: dict[str, set[int]] = {}
    token_frequency: Counter[str] = Counter()
    for index, (_, item) in enumerate(new_unmatched):
        normalized = re.sub(r"\s+", " ", str(item.get("content") or "")).casefold()
        tokens = set(re.findall(r"[0-9a-zа-яё]{4,}", normalized))
        new_tokens.append((normalized, tokens))
        token_frequency.update(tokens)
        for token in tokens:
            token_index.setdefault(token, set()).add(index)

    candidates: list[tuple[float, int, int]] = []
    for old_index, (_, item) in enumerate(old_unmatched):
        before = re.sub(r"\s+", " ", str(item.get("content") or "")).casefold()
        before_tokens = set(re.findall(r"[0-9a-zа-яё]{4,}", before))
        if len(before) < 40 or not before_tokens:
            continue
        candidate_indexes: set[int] = set()
        rare_tokens = sorted(before_tokens, key=lambda token: token_frequency.get(token, 0))[:12]
        for token in rare_tokens:
            candidate_indexes.update(token_index.get(token, set()))
        for new_index in candidate_indexes:
            after, after_tokens = new_tokens[new_index]
            if len(after) < 40 or not after_tokens:
                continue
            length_ratio = min(len(before), len(after)) / max(len(before), len(after))
            if length_ratio < 0.62:
                continue
            overlap = len(before_tokens & after_tokens) / max(1, min(len(before_tokens), len(after_tokens)))
            if overlap < 0.62:
                continue
            matcher = SequenceMatcher(a=before, b=after, autojunk=False)
            if matcher.quick_ratio() < 0.80:
                continue
            similarity = matcher.ratio()
            if similarity >= 0.82:
                candidates.append((similarity, old_index, new_index))

    used_old: set[int] = set()
    used_new: set[int] = set()
    for similarity, old_index, new_index in sorted(candidates, reverse=True):
        if old_index in used_old or new_index in used_new:
            continue
        old_path, old_item = old_unmatched[old_index]
        new_path, new_item = new_unmatched[new_index]
        changes.append({
            "section_path": new_path,
            "previous_section_path": old_path,
            "change_type": "moved",
            "before_text": str(old_item.get("content") or "").strip(),
            "after_text": str(new_item.get("content") or "").strip(),
            "summary": f"Похожее положение перенесено или перенумеровано: {old_path} → {new_path} (сходство текста: {similarity:.0%}). Требуется юридическая проверка.",
        })
        used_old.add(old_index)
        used_new.add(new_index)

    for index, (section_path, item) in enumerate(old_unmatched):
        if index in used_old:
            continue
        changes.append({
            "section_path": section_path,
            "change_type": "repealed",
            "before_text": item["content"],
            "after_text": None,
            "summary": f"Структурная единица отсутствует в новой редакции: {section_path}. Возможен перенос или отмена; требуется юридическая проверка.",
        })
    for index, (section_path, item) in enumerate(new_unmatched):
        if index in used_new:
            continue
        changes.append({
            "section_path": section_path,
            "change_type": "added",
            "before_text": None,
            "after_text": item["content"],
            "summary": f"Добавлена новая структурная единица: {section_path}. Требуется юридическая проверка.",
        })
    return changes



def store_legal_snapshot(
    db: Session,
    document_id: UUID,
    full_text: str,
    source_url: str,
    *,
    version_label: str | None = None,
    published_at=None,
    effective_from: date | None = None,
    effective_to: date | None = None,
    legal_status: str = "unverified",
) -> dict:
    """Persist an immutable source snapshot, structural chunks and mechanical diffs."""
    if legal_status not in {"in_force", "not_yet_in_force", "repealed", "project", "unverified"}:
        raise ValueError("Unsupported legal status")
    document = db.get(LegalDocument, document_id)
    if document is None:
        raise ValueError("Legal document not found")
    normalized_text = full_text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized_text:
        raise ValueError("Legal document text is empty")

    content_hash = hashlib.sha256(normalized_text.encode("utf-8")).hexdigest()
    existing = db.query(LegalDocumentVersion).filter(
        LegalDocumentVersion.document_id == document_id,
        LegalDocumentVersion.content_hash == content_hash,
    ).first()
    if existing is not None:
        # The text snapshot is immutable; only its applicability metadata can advance
        # when a scheduled edition becomes the current official edition.
        if not (existing.legal_status == "in_force" and legal_status == "not_yet_in_force"):
            if version_label:
                existing.version_label = version_label
            if effective_from and (
                existing.effective_from is None or effective_from < existing.effective_from
            ):
                existing.effective_from = effective_from
            existing.effective_to = effective_to
            existing.legal_status = legal_status
            existing.source_url = source_url
            db.query(LegalChunk).filter(
                LegalChunk.version_id == existing.id
            ).update({
                LegalChunk.effective_from: existing.effective_from,
                LegalChunk.effective_to: existing.effective_to,
                LegalChunk.legal_status: existing.legal_status,
                LegalChunk.source_url: source_url,
            }, synchronize_session=False)
        db.flush()
        return {"created": False, "version_id": str(existing.id), "chunks": 0, "changes": 0}

    previous_query = db.query(LegalDocumentVersion).filter(
        LegalDocumentVersion.document_id == document_id
    )
    if effective_from is not None:
        previous_query = previous_query.filter(
            or_(
                LegalDocumentVersion.effective_from.is_(None),
                LegalDocumentVersion.effective_from <= effective_from,
            )
        )
    previous = previous_query.order_by(
        LegalDocumentVersion.effective_from.desc().nullslast(),
        LegalDocumentVersion.retrieved_at.desc(),
    ).first()
    if (
        previous is not None
        and previous.effective_from is not None
        and effective_from is not None
        and previous.effective_from < effective_from
    ):
        previous.effective_to = effective_from - timedelta(days=1)
        db.query(LegalChunk).filter(
            LegalChunk.version_id == previous.id
        ).update({LegalChunk.effective_to: previous.effective_to}, synchronize_session=False)

    version = LegalDocumentVersion(
        document_id=document_id,
        version_label=version_label,
        content_hash=content_hash,
        source_url=source_url,
        full_text=normalized_text,
        published_at=published_at,
        effective_from=effective_from,
        effective_to=effective_to,
        legal_status=legal_status,
    )
    db.add(version)
    db.flush()

    chunks = split_legal_text(normalized_text)
    for item in chunks:
        db.add(LegalChunk(
            document_id=document_id,
            version_id=version.id,
            section_path=item["section_path"],
            article_number=item["article_number"],
            part_number=item["part_number"],
            heading=item["heading"],
            content=item["content"],
            ordinal=item["ordinal"],
            effective_from=effective_from,
            effective_to=effective_to,
            legal_status=legal_status,
            source_url=source_url,
        ))

    changes = []
    if previous is not None:
        previous_chunks = db.query(LegalChunk).filter(
            LegalChunk.version_id == previous.id
        ).all()
        old_sections = [{"section_path": item.section_path, "content": item.content} for item in previous_chunks]
        changes = diff_legal_sections(old_sections, chunks)
        for item in changes:
            db.add(LegalChange(
                document_id=document_id,
                previous_version_id=previous.id,
                current_version_id=version.id,
                section_path=item["section_path"],
                previous_section_path=item.get("previous_section_path"),
                change_type=item["change_type"],
                before_text=item["before_text"],
                after_text=item["after_text"],
                summary=item["summary"],
                effective_from=effective_from,
                is_verified=False,
            ))

    db.flush()
    return {
        "created": True,
        "version_id": str(version.id),
        "chunks": len(chunks),
        "changes": len(changes),
    }
