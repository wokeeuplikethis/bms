from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from typing import Literal
from sqlalchemy import func, or_, text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_csrf
from app.core.database import get_db
from app.models.identity import User
from app.models.business import Business, BusinessOkved
from app.models.legislation import LawSource, LegalDocument
from app.models.territory import Territory
from app.models.legal_text import LegalChunk, LegalDocumentVersion, LegalChange
from app.models.procurement import ProcurementProfile
from app.models.applicability import ApplicabilityRule
from app.models.territory import Territory
from app.schemas.legislation import LawSourceResponse, LegalDocumentResponse, SourceSyncResponse
from app.schemas.legal_review import LegalChangeVerificationPayload
from app.services.source_sync import sync_source
from app.services.applicability import evaluate_document_applicability, persist_applicability_result, recalculate_applicability
from app.services.audit import record_admin_audit
from app.models.audit import AdminAuditEvent

router = APIRouter(prefix="/legislation", tags=["legislation monitoring"])


@router.get("/sources", response_model=list[LawSourceResponse])
def list_sources(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sources = db.query(LawSource).order_by(LawSource.name.asc()).all()
    return [LawSourceResponse(
        id=str(source.id), slug=source.slug, name=source.name, owner=source.owner,
        source_type=source.source_type, content_class=source.content_class, access_mode=source.access_mode,
        website_url=source.website_url, is_enabled=source.is_enabled,
        polling_interval_minutes=source.polling_interval_minutes, last_checked_at=source.last_checked_at,
        last_success_at=source.last_success_at, last_error=source.last_error,
    ) for source in sources]


@router.get("/documents", response_model=list[LegalDocumentResponse])
def list_documents(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.query(LegalDocument, LawSource.name).join(LawSource, LegalDocument.source_id == LawSource.id).order_by(
        LegalDocument.published_at.desc().nullslast(), LegalDocument.first_seen_at.desc()
    ).offset(offset).limit(limit).all()
    return [LegalDocumentResponse(
        id=str(document.id), source_id=str(document.source_id), source_name=source_name,
        title=document.title, summary=document.summary, document_url=document.document_url,
        document_type=document.document_type, legal_status=document.legal_status,
        published_at=document.published_at, first_seen_at=document.first_seen_at,
        territory_level=document.territory_level, territory_code=document.territory_code,
        topics=document.topics or [], legal_forms=document.legal_forms or [], procurement_law=document.procurement_law,
    ) for document, source_name in rows]


class DocumentApplicabilityPayload(BaseModel):
    territory_level: Literal["unknown", "federal", "region", "municipality"] = "unknown"
    territory_code: str | None = Field(default=None, max_length=32)
    topics: list[str] = Field(default_factory=list, max_length=30)
    legal_forms: list[Literal["IP", "LEGAL_ENTITY"]] = Field(default_factory=list, max_length=2)
    procurement_law: Literal["44_fz", "223_fz"] | None = None
    law_code: Literal["44_fz", "223_fz"] | None = None

    @model_validator(mode="after")
    def normalize_classification(self):
        if self.law_code and self.procurement_law and self.law_code != self.procurement_law:
            raise ValueError("Код закона и закон закупки должны совпадать")
        if self.law_code is None and self.procurement_law is not None:
            self.law_code = self.procurement_law
        if self.procurement_law is None and self.law_code is not None:
            self.procurement_law = self.law_code
        self.topics = list(dict.fromkeys(item.strip() for item in self.topics if item.strip()))[:30]
        if self.territory_level == "federal":
            self.territory_code = "RU"
        elif self.territory_level == "unknown":
            self.territory_code = None
        elif not self.territory_code:
            raise ValueError("Для регионального или муниципального документа укажите территорию")
        return self


@router.patch("/admin/documents/{document_id}/applicability")
def update_document_applicability(
    document_id: UUID,
    payload: DocumentApplicabilityPayload,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    document = db.query(LegalDocument).filter(LegalDocument.id == document_id).first()
    if document is None:
        raise HTTPException(status_code=404, detail="Legal document not found")
    if payload.territory_level in {"region", "municipality"}:
        territory = db.get(Territory, payload.territory_code)
        if territory is None or territory.level != payload.territory_level:
            raise HTTPException(status_code=422, detail="Выбранная территория не найдена в справочнике или имеет другой уровень")
    elif payload.territory_level == "federal" and db.get(Territory, "RU") is None:
        raise HTTPException(status_code=422, detail="В справочнике отсутствует код Российской Федерации")
    before = {
        "territory_level": document.territory_level,
        "territory_code": document.territory_code,
        "topics": document.topics,
        "legal_forms": document.legal_forms,
        "procurement_law": document.procurement_law,
        "law_code": document.law_code,
    }
    document.territory_level = payload.territory_level
    document.territory_code = payload.territory_code
    document.topics = payload.topics
    document.legal_forms = payload.legal_forms
    document.procurement_law = payload.procurement_law
    document.law_code = payload.law_code
    db.flush()
    recalculate_applicability(db, document_ids=[document.id])
    record_admin_audit(
        db, user.id, "legal_document.applicability_updated", "legal_document",
        str(document.id), {"before": before, "after": payload.model_dump()},
    )
    db.commit()
    db.refresh(document)
    return {
        "id": str(document.id),
        "territory_level": document.territory_level,
        "territory_code": document.territory_code,
        "topics": document.topics or [],
        "legal_forms": document.legal_forms or [],
        "procurement_law": document.procurement_law,
        "law_code": document.law_code,
    }


class LawSourceUpdatePayload(BaseModel):
    is_enabled: bool | None = None
    polling_interval_minutes: int | None = Field(default=None, ge=30, le=10080)
    default_territory_level: Literal["unknown", "federal", "region", "municipality"] | None = None
    default_territory_code: str | None = Field(default=None, max_length=32)


@router.patch("/admin/sources/{source_id}")
def update_law_source(
    source_id: UUID,
    payload: LawSourceUpdatePayload,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    source = db.query(LawSource).filter(LawSource.id == source_id).first()
    if source is None:
        raise HTTPException(status_code=404, detail="Law source not found")
    values = payload.model_dump(exclude_unset=True)
    if values.get("is_enabled") is True and source.access_mode not in {"rss", "html", "pravo_consolidated"}:
        raise HTTPException(
            status_code=422,
            detail="Для этого источника ещё не настроен автоматический коннектор.",
        )
    territory_level = values.get("default_territory_level", source.default_territory_level)
    territory_code = values.get("default_territory_code", source.default_territory_code)
    if territory_level == "unknown" and territory_code:
        raise HTTPException(status_code=422, detail="Для неизвестной территории нельзя указывать код.")
    if territory_level != "unknown" and not territory_code:
        raise HTTPException(status_code=422, detail="Выберите код территории из справочника.")
    if territory_level == "federal" and territory_code != "RU":
        raise HTTPException(status_code=422, detail="Для федерального уровня используется код RU.")
    if territory_code:
        territory = db.query(Territory).filter(
            Territory.code == territory_code,
            Territory.level == ("country" if territory_level == "federal" else territory_level),
            Territory.is_active.is_(True),
        ).first()
        if territory is None:
            raise HTTPException(status_code=422, detail="Код территории не найден в актуальном справочнике.")
    was_enabled = source.is_enabled
    before = {
        "is_enabled": source.is_enabled,
        "polling_interval_minutes": source.polling_interval_minutes,
        "default_territory_level": source.default_territory_level,
        "default_territory_code": source.default_territory_code,
    }
    for key, value in values.items():
        setattr(source, key, value)
    if not was_enabled and source.is_enabled:
        source.last_checked_at = None
        source.last_error = None
    record_admin_audit(db, user.id, "law_source.updated", "law_source", str(source.id), {
        "before": before,
        "after": {
            "is_enabled": source.is_enabled,
            "polling_interval_minutes": source.polling_interval_minutes,
            "default_territory_level": source.default_territory_level,
            "default_territory_code": source.default_territory_code,
        },
    })
    db.commit()
    db.refresh(source)
    return {
        "id": str(source.id),
        "slug": source.slug,
        "is_enabled": source.is_enabled,
        "polling_interval_minutes": source.polling_interval_minutes,
        "last_checked_at": source.last_checked_at,
        "last_success_at": source.last_success_at,
        "last_error": source.last_error,
        "default_territory_level": source.default_territory_level,
        "default_territory_code": source.default_territory_code,
    }


@router.post("/sync", response_model=SourceSyncResponse)
def sync_sources(user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    sources = db.query(LawSource).filter(LawSource.is_enabled.is_(True), LawSource.access_mode.in_(["rss", "html", "pravo_consolidated"])).order_by(LawSource.name).all()
    results = [sync_source(db, source) for source in sources]
    record_admin_audit(db, user.id, "legislation.sync", "law_sources", None, {"sources_checked": len(results), "items_created": sum(int(item.get("items_created", 0) or 0) for item in results), "failed": sum(1 for item in results if item.get("status") != "success")})
    db.commit()
    return SourceSyncResponse(results=results)



@router.get("/business-feed/{business_id}")
def list_business_feed(
    business_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    business = db.query(Business).filter(
        Business.id == business_id,
        Business.owner_user_id == user.id,
    ).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business profile not found")

    okved_codes = [
        row[0] for row in db.query(BusinessOkved.okved_code)
        .filter(BusinessOkved.business_id == business.id).all()
    ]
    procurement_profile = db.query(ProcurementProfile).filter(
        ProcurementProfile.business_id == business.id
    ).first()
    rules = db.query(ApplicabilityRule).filter(ApplicabilityRule.is_active.is_(True)).all()
    rule_version = max((rule.version for rule in rules), default=1)
    rows = db.query(LegalDocument, LawSource.name).join(
        LawSource, LegalDocument.source_id == LawSource.id
    ).filter(
        LegalDocument.document_type != "normative_base_text"
    ).order_by(
        LegalDocument.published_at.desc().nullslast(),
        LegalDocument.first_seen_at.desc(),
    ).limit(300).all()

    matched = []
    for document, source_name in rows:
        relevance = evaluate_document_applicability(
            business, document, rules,
            okved_codes=okved_codes,
            procurement_profile=procurement_profile,
        )
        persist_applicability_result(db, business.id, document.id, relevance, rule_version)
        if relevance["status"] not in {"relevant", "possible"} or not relevance["matched_rules"]:
            continue
        matched.append({
            "id": str(document.id),
            "source_id": str(document.source_id),
            "source_name": source_name,
            "title": document.title,
            "summary": document.summary[:1800] if document.summary else None,
            "document_url": document.document_url,
            "document_type": document.document_type,
            "legal_status": document.legal_status,
            "published_at": document.published_at,
            "first_seen_at": document.first_seen_at,
            "category": relevance["matched_rules"][0]["topic"],
            "relevance_level": relevance["relevance_level"],
            "relevance_reason": " ".join(relevance["match_reasons"]) or "Совпадение требует дополнительной проверки.",
            "applicability_status": relevance["status"],
            "applicability_label": relevance["status_label"],
            "missing_fields": relevance["missing_fields"],
            "matched_traits": relevance.get("matched_traits", []),
            "matched_rules": relevance["matched_rules"],
            "score": relevance["score"],
        })
    db.commit()
    return matched


@router.get("/business-search/{business_id}")
def search_business_documents(
    business_id: str,
    q: str = Query(min_length=2, max_length=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    business = db.query(Business).filter(
        Business.id == business_id,
        Business.owner_user_id == user.id,
    ).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business profile not found")

    tokens = [token.strip(".,!?;:\"'()[]{}").lower() for token in q.split()]
    tokens = [token for token in tokens if len(token) >= 2][:8]
    if not tokens:
        return []

    conditions = []
    for token in tokens:
        escaped = token.replace("%", "\\%").replace("_", "\\_")
        pattern = "%" + escaped + "%"
        conditions.append(or_(
            LegalDocument.title.ilike(pattern, escape="\\"),
            LegalDocument.summary.ilike(pattern, escape="\\"),
        ))

    rows = db.query(LegalDocument, LawSource.name).join(
        LawSource, LegalDocument.source_id == LawSource.id
    ).filter(or_(*conditions)).order_by(
        LegalDocument.published_at.desc().nullslast(),
        LegalDocument.first_seen_at.desc(),
    ).limit(30).all()

    return [{
        "id": str(document.id),
        "source_id": str(document.source_id),
        "source_name": source_name,
        "title": document.title,
        "summary": document.summary,
        "document_url": document.document_url,
        "document_type": document.document_type,
        "legal_status": document.legal_status,
        "published_at": document.published_at,
        "first_seen_at": document.first_seen_at,
        "category": "Результат поиска",
        "relevance_level": "medium",
        "relevance_reason": "Найдено по совпадению слов в сохранённой публикации. Юридическая применимость требует проверки по первоисточнику.",
    } for document, source_name in rows]


@router.get("/business-legal-search/{business_id}")
def search_business_legal_text(
    business_id: str,
    q: str = Query(min_length=2, max_length=300),
    limit: int = Query(default=30, ge=1, le=100),
    law: str = Query(default="all", pattern="^(all|44_fz|223_fz)$"),
    status: str = Query(default="in_force", pattern="^(in_force|future|expired|all)$"),
    article: str | None = Query(default=None, max_length=40),
    valid_from: date | None = Query(default=None),
    valid_to: date | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Search applicable official legal fragments using lexical + trigram retrieval and RRF."""
    from app.services.retrieval import reciprocal_rank_fusion

    business = db.query(Business).filter(
        Business.id == business_id,
        Business.owner_user_id == user.id,
    ).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business profile not found")

    if valid_from and valid_to and valid_from > valid_to:
        raise HTTPException(status_code=422, detail="Начало периода не может быть позже его окончания.")
    today = datetime.now(ZoneInfo("Europe/Moscow")).date()
    vector = func.to_tsvector("russian", LegalChunk.content)
    text_query = func.plainto_tsquery("russian", q)
    lexical_rank = func.ts_rank_cd(vector, text_query).label("lexical_rank")
    word_rank = func.word_similarity(q.strip(), LegalChunk.content).label("word_similarity_rank")

    base = db.query(
        LegalChunk,
        LegalDocument,
        LawSource.name.label("source_name"),
        LegalDocumentVersion.version_label,
    ).join(
        LegalDocument, LegalDocument.id == LegalChunk.document_id
    ).join(
        LegalDocumentVersion, LegalDocumentVersion.id == LegalChunk.version_id
    ).join(
        LawSource, LawSource.id == LegalDocument.source_id
    )
    if status == "in_force":
        base = base.filter(
            LegalChunk.legal_status == "in_force",
            or_(LegalChunk.effective_from.is_(None), LegalChunk.effective_from <= today),
            or_(LegalChunk.effective_to.is_(None), LegalChunk.effective_to >= today),
        )
    elif status == "future":
        base = base.filter(or_(LegalChunk.legal_status == "not_yet_in_force", LegalChunk.effective_from > today))
    elif status == "expired":
        base = base.filter(or_(LegalChunk.legal_status == "repealed", LegalChunk.effective_to < today))
    if law == "44_fz":
        base = base.filter(LegalDocument.law_code == "44_fz")
    elif law == "223_fz":
        base = base.filter(LegalDocument.law_code == "223_fz")
    if article:
        base = base.filter(LegalChunk.article_number.ilike("%" + article.strip() + "%"))
    if valid_from:
        base = base.filter(or_(LegalChunk.effective_to.is_(None), LegalChunk.effective_to >= valid_from))
    if valid_to:
        base = base.filter(or_(LegalChunk.effective_from.is_(None), LegalChunk.effective_from <= valid_to))

    lexical_rows = base.add_columns(lexical_rank).filter(
        vector.op("@@")(text_query)
    ).order_by(
        lexical_rank.desc(),
        LegalChunk.document_id.asc(),
        LegalChunk.ordinal.asc(),
    ).limit(limit * 3).all()

    word_rows = []
    if len(q.strip()) >= 3:
        # The %> operator is the commutator of <% and can use the GIN
        # gin_trgm_ops index on legal_chunks.content.
        db.execute(text("SET LOCAL pg_trgm.word_similarity_threshold = 0.25"))
        word_rows = base.add_columns(word_rank).filter(
            LegalChunk.content.op("%>")(q.strip())
        ).order_by(
            word_rank.desc(),
            LegalChunk.document_id.asc(),
            LegalChunk.ordinal.asc(),
        ).limit(limit * 3).all()

    lexical_ids = [str(row[0].id) for row in lexical_rows]
    word_ids = [str(row[0].id) for row in word_rows]
    fused = reciprocal_rank_fusion({
        "full_text": lexical_ids,
        "word_similarity": word_ids,
    })
    rows_by_id = {
        str(row[0].id): row
        for row in [*lexical_rows, *word_rows]
    }

    results = []
    for chunk_id, fused_score, methods in fused[:limit]:
        chunk, document, source_name, version_label = rows_by_id[chunk_id][:4]
        results.append({
            "id": chunk_id,
            "document_id": str(document.id),
            "document_title": document.title,
            "source_name": source_name,
            "article_number": chunk.article_number,
            "part_number": chunk.part_number,
            "heading": chunk.heading,
            "content": chunk.content,
            "source_url": chunk.source_url,
            "version_label": version_label,
            "effective_from": chunk.effective_from,
            "effective_to": chunk.effective_to,
            "legal_status": chunk.legal_status,
            "rank": fused_score,
            "retrieval_methods": methods,
        })
    return results


@router.get("/business-changes/{business_id}")
def list_business_legal_changes(
    business_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return detected procurement-law text diffs with explicit verification state."""
    business = db.query(Business).filter(
        Business.id == business_id,
        Business.owner_user_id == user.id,
    ).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business profile not found")

    profile = db.query(ProcurementProfile).filter(
        ProcurementProfile.business_id == business.id
    ).first()
    if profile is None or profile.participation_status not in {"planning", "participating"}:
        return []
    law = profile.procurement_law
    law_conditions = []
    if law in {"44_fz", "both"}:
        law_conditions.append(LegalDocument.law_code == "44_fz")
    if law in {"223_fz", "both"}:
        law_conditions.append(LegalDocument.law_code == "223_fz")
    if not law_conditions:
        return []

    rows = db.query(
        LegalChange,
        LegalDocument,
        LawSource.name.label("source_name"),
        LegalDocumentVersion.version_label,
    ).join(
        LegalDocument, LegalDocument.id == LegalChange.document_id
    ).join(
        LawSource, LawSource.id == LegalDocument.source_id
    ).outerjoin(
        LegalDocumentVersion,
        LegalDocumentVersion.id == LegalChange.current_version_id,
    ).filter(
        LegalDocument.document_type == "normative_base_text",
        or_(*law_conditions),
    ).order_by(
        LegalChange.effective_from.desc().nullslast(),
        LegalChange.detected_at.desc(),
    ).limit(limit).all()

    today = datetime.now(ZoneInfo("Europe/Moscow")).date()
    results = []
    for change, document, source_name, version_label in rows:
        effective_state = (
            "in_force" if change.effective_from and change.effective_from <= today
            else "future" if change.effective_from
            else "date_unverified"
        )
        results.append({
            "id": str(change.id),
            "document_title": document.title,
            "source_name": source_name,
            "document_url": document.document_url,
            "version_label": version_label,
            "section_path": change.section_path,
            "previous_section_path": change.previous_section_path,
            "change_type": change.change_type,
            "summary": change.summary,
            "before_text": change.before_text,
            "after_text": change.after_text,
            "effective_from": change.effective_from,
            "effective_state": effective_state,
            "is_verified": change.is_verified,
            "verified_at": change.verified_at,
            "verification_note": change.verification_note,
            "review_status": change.review_status,
            "reviewed_at": change.reviewed_at,
            "review_note": change.review_note,
            "detected_at": change.detected_at,
        })
    return results


@router.get("/admin/changes")
def list_legal_changes_for_review(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    verified: bool | None = Query(default=None),
    review_status: Literal["unreviewed", "confirmed", "rejected"] | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    query = db.query(
        LegalChange,
        LegalDocument,
        LawSource.name.label("source_name"),
    ).join(
        LegalDocument, LegalDocument.id == LegalChange.document_id
    ).join(
        LawSource, LawSource.id == LegalDocument.source_id
    ).filter(
        LegalDocument.document_type == "normative_base_text",
    )
    if review_status is not None:
        query = query.filter(LegalChange.review_status == review_status)
    elif verified is not None:
        query = query.filter(LegalChange.is_verified.is_(verified))
    rows = query.order_by(
        LegalChange.review_status.asc(),
        LegalChange.detected_at.desc(),
    ).offset(offset).limit(limit).all()
    return [{
        "id": str(change.id),
        "document_title": document.title,
        "source_name": source_name,
        "document_url": document.document_url,
        "section_path": change.section_path,
        "previous_section_path": change.previous_section_path,
        "change_type": change.change_type,
        "summary": change.summary,
        "before_text": change.before_text,
        "after_text": change.after_text,
        "effective_from": change.effective_from,
        "is_verified": change.is_verified,
        "verified_at": change.verified_at,
        "verification_note": change.verification_note,
        "review_status": change.review_status,
        "reviewed_at": change.reviewed_at,
        "review_note": change.review_note,
        "detected_at": change.detected_at,
    } for change, document, source_name in rows]


@router.get("/admin/audit")
def list_admin_audit(
    limit: int = Query(default=100, ge=1, le=250),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    rows = db.query(AdminAuditEvent, User.email).outerjoin(
        User, User.id == AdminAuditEvent.actor_user_id
    ).order_by(AdminAuditEvent.created_at.desc()).offset(offset).limit(limit).all()
    return [{
        "id": str(event.id),
        "actor_email": email,
        "action": event.action,
        "entity_type": event.entity_type,
        "entity_id": event.entity_id,
        "details": event.details or {},
        "created_at": event.created_at,
    } for event, email in rows]


@router.patch("/admin/changes/{change_id}/verification")
def verify_legal_change(
    change_id: UUID,
    payload: LegalChangeVerificationPayload,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    change = db.query(LegalChange).filter(LegalChange.id == change_id).first()
    if change is None:
        raise HTTPException(status_code=404, detail="Legal change not found")
    note = payload.review_note.strip()
    now = datetime.now(timezone.utc)
    change.review_status = payload.decision
    change.review_note = note
    change.reviewed_by_user_id = user.id
    change.reviewed_at = now
    change.is_verified = payload.decision == "confirmed"
    change.verification_note = note
    change.verified_by_user_id = user.id if change.is_verified else None
    change.verified_at = now if change.is_verified else None
    record_admin_audit(db, user.id, "legal_change.reviewed", "legal_change", str(change.id), {"document_id": str(change.document_id), "section_path": change.section_path, "decision": payload.decision, "review_note": note})
    db.commit()
    db.refresh(change)
    return {
        "id": str(change.id),
        "is_verified": change.is_verified,
        "verified_at": change.verified_at,
        "verification_note": change.verification_note,
        "review_status": change.review_status,
        "reviewed_at": change.reviewed_at,
        "review_note": change.review_note,
    }
