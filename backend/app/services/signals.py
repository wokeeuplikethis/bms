from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from decimal import Decimal

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.applicability import ApplicabilityResult
from app.models.business import Business, BusinessOkved
from app.models.legal_text import LegalChange
from app.models.legislation import LawSource, LegalDocument
from app.models.procurement import ProcurementProfile
from app.models.procurement_data import ProcurementNotice, ProcurementSource
from app.models.signals import BusinessDeadline, Signal, SignalScoringConfig


DEFAULT_SCORING = {
    "urgency_weight": 0.55,
    "impact_weight": 0.45,
    "profile_completeness_weight": 0.40,
    "match_quality_weight": 0.35,
    "verification_weight": 0.25,
}


def score_urgency(due_at: datetime | None, now: datetime | None = None) -> int:
    if due_at is None:
        return 25
    now = now or datetime.now(timezone.utc)
    if due_at.tzinfo is None:
        due_at = due_at.replace(tzinfo=timezone.utc)
    days = (due_at - now).total_seconds() / 86400
    if days <= 0:
        return 100
    if days <= 3:
        return 90
    if days <= 7:
        return 75
    if days <= 30:
        return 55
    return 25


def profile_completeness(business: Business, okved_codes: list[str], procurement_profile: ProcurementProfile | None) -> int:
    known = [
        bool(business.legal_form),
        bool(okved_codes),
        bool(business.region_territory_code),
        bool(business.tax_regime),
        business.has_employees is not None,
        bool(procurement_profile and procurement_profile.participation_status != "unknown"),
    ]
    return round(sum(known) * 100 / len(known))


def _weights(config: SignalScoringConfig | None) -> dict[str, float]:
    if config is None:
        return DEFAULT_SCORING.copy()
    values = {key: float(getattr(config, key)) for key in DEFAULT_SCORING}
    if abs(values["urgency_weight"] + values["impact_weight"] - 1.0) > 0.001:
        values["urgency_weight"], values["impact_weight"] = 0.55, 0.45
    confidence_sum = values["profile_completeness_weight"] + values["match_quality_weight"] + values["verification_weight"]
    if confidence_sum <= 0:
        values["profile_completeness_weight"], values["match_quality_weight"], values["verification_weight"] = 0.40, 0.35, 0.25
    else:
        for key in ("profile_completeness_weight", "match_quality_weight", "verification_weight"):
            values[key] /= confidence_sum
    return values


def calculate_scores(
    *,
    urgency: int,
    impact: int,
    profile_score: int,
    match_quality: int,
    verification_score: int,
    config: SignalScoringConfig | None = None,
) -> tuple[int, int, dict, dict]:
    weights = _weights(config)
    significance = round(weights["urgency_weight"] * urgency + weights["impact_weight"] * impact)
    confidence = round(
        weights["profile_completeness_weight"] * profile_score
        + weights["match_quality_weight"] * match_quality
        + weights["verification_weight"] * verification_score
    )
    scoring = {
        "formula": "urgency × urgency_weight + impact × impact_weight",
        "urgency": urgency, "impact": impact,
        "urgency_weight": weights["urgency_weight"], "impact_weight": weights["impact_weight"],
        "config_version": getattr(config, "version", 1),
    }
    confidence_details = {
        "formula": "profile_completeness × profile_weight + match_quality × match_weight + verification × verification_weight",
        "profile_completeness": profile_score, "match_quality": match_quality, "verification": verification_score,
        "profile_completeness_weight": weights["profile_completeness_weight"],
        "match_quality_weight": weights["match_quality_weight"],
        "verification_weight": weights["verification_weight"],
        "config_version": getattr(config, "version", 1),
    }
    return max(0, min(100, significance)), max(0, min(100, confidence)), scoring, confidence_details


def _upsert_signal(
    db: Session,
    *,
    business_id,
    dedup_key: str,
    signal_type: str,
    title: str,
    what_happened: str,
    why_relevant: str,
    recommended_action: str,
    due_at: datetime | None,
    impact: int,
    profile_score: int,
    match_quality: int,
    verification_status: str,
    sources: list[dict],
    source_document_id=None,
    source_legal_change_id=None,
    source_procurement_notice_id=None,
    source_deadline_id=None,
    now: datetime | None = None,
    past_due_is_urgent: bool = True,
) -> Signal:
    now = now or datetime.now(timezone.utc)
    config = db.get(SignalScoringConfig, 1)
    urgency = score_urgency(due_at, now) if past_due_is_urgent or due_at is None or due_at >= now else 25
    verification_score = {"verified": 100, "source_data": 80, "unverified": 45, "rejected": 0}.get(verification_status, 35)
    significance, confidence, scoring, confidence_details = calculate_scores(
        urgency=urgency, impact=impact, profile_score=profile_score,
        match_quality=match_quality, verification_score=verification_score, config=config,
    )
    signal = db.query(Signal).filter(
        Signal.business_id == business_id,
        Signal.dedup_key == dedup_key,
    ).first()
    if signal is None:
        signal = Signal(business_id=business_id, dedup_key=dedup_key, signal_type=signal_type)
        db.add(signal)
    signal.signal_type = signal_type
    signal.title = title[:500]
    signal.what_happened = what_happened
    signal.why_relevant = why_relevant
    signal.recommended_action = recommended_action
    signal.due_at = due_at
    signal.urgency_score = urgency
    signal.impact_score = impact
    signal.significance = significance
    signal.confidence = confidence
    signal.scoring_breakdown = scoring
    signal.confidence_breakdown = confidence_details
    signal.verification_status = verification_status
    signal.sources = sources
    signal.source_document_id = source_document_id
    signal.source_legal_change_id = source_legal_change_id
    signal.source_procurement_notice_id = source_procurement_notice_id
    signal.source_deadline_id = source_deadline_id
    # Keep user workflow state and the reason for dismissal on refresh.
    return signal


def materialize_business_signals(db: Session, business: Business) -> list[Signal]:
    now = datetime.now(timezone.utc)
    procurement_profile = db.query(ProcurementProfile).filter(
        ProcurementProfile.business_id == business.id
    ).first()
    okved_codes = [
        row[0] for row in db.query(BusinessOkved.okved_code)
        .filter(BusinessOkved.business_id == business.id).all()
    ]
    profile_score = profile_completeness(business, okved_codes, procurement_profile)
    results = db.query(ApplicabilityResult, LegalDocument, LawSource.name).join(
        LegalDocument, LegalDocument.id == ApplicabilityResult.document_id
    ).join(LawSource, LawSource.id == LegalDocument.source_id).filter(
        ApplicabilityResult.business_id == business.id,
        ApplicabilityResult.status.in_({"relevant", "possible"}),
    ).all()

    for result, document, source_name in results:
        if not result.matched_rules:
            continue
        latest_change = db.query(LegalChange).filter(
            LegalChange.document_id == document.id
        ).order_by(LegalChange.detected_at.desc()).first()
        due_at = None
        if latest_change and latest_change.effective_from:
            due_at = datetime.combine(latest_change.effective_from, time.min, tzinfo=timezone.utc)
        verification = "verified" if latest_change and latest_change.review_status == "confirmed" else "rejected" if latest_change and latest_change.review_status == "rejected" else "unverified"
        reasons = [item.get("explanation", "") for item in result.matched_rules if item.get("explanation")]
        source = {
            "label": source_name,
            "url": document.document_url,
            "published_at": document.published_at.isoformat() if document.published_at else None,
            "document_id": str(document.id),
        }
        if latest_change:
            source["legal_change_id"] = str(latest_change.id)
        _upsert_signal(
            db, business_id=business.id, dedup_key="document:" + str(document.id),
            signal_type="publication", title=document.title,
            what_happened=document.summary or document.title,
            why_relevant=" ".join(reasons) or "Совпадение найдено правилами профиля; требуется проверить первоисточник.",
            recommended_action="Откройте первоисточник и проверьте, какие положения относятся к вашей деятельности. Автоматическое совпадение не является юридическим заключением.",
            due_at=due_at, impact=55, profile_score=profile_score,
            match_quality=result.score, verification_status=verification,
            sources=[source], source_document_id=document.id, now=now, past_due_is_urgent=False,
        )

    participates = bool(procurement_profile and procurement_profile.participation_status in {"planning", "participating"})
    if participates and procurement_profile:
        selected_laws = {"44_fz", "223_fz"} if procurement_profile.procurement_law == "both" else {procurement_profile.procurement_law}
        law_conditions = []
        if "44_fz" in selected_laws:
            law_conditions.append(LegalDocument.law_code == "44_fz")
        if "223_fz" in selected_laws:
            law_conditions.append(LegalDocument.law_code == "223_fz")
        if law_conditions:
            changes = db.query(LegalChange, LegalDocument, LawSource.name).join(
                LegalDocument, LegalDocument.id == LegalChange.document_id
            ).join(LawSource, LawSource.id == LegalDocument.source_id).filter(
                LegalDocument.document_type == "normative_base_text",
                or_(*law_conditions),
            ).all()
            for change, document, source_name in changes:
                due_at = datetime.combine(change.effective_from, time.min, tzinfo=timezone.utc) if change.effective_from else None
                verification = "verified" if change.review_status == "confirmed" else "rejected" if change.review_status == "rejected" else "unverified"
                _upsert_signal(
                    db, business_id=business.id, dedup_key="legal-change:" + str(change.id),
                    signal_type="legal_change", title="Изменение закупочного законодательства: " + document.title,
                    what_happened=change.summary or change.after_text or "Обнаружено различие в тексте редакций.",
                    why_relevant="Бизнес указал участие в закупках по выбранному закону: " + procurement_profile.procurement_law + ".",
                    recommended_action="Сопоставьте подтверждённое изменение с вашими закупочными процедурами. Непроверенные различия не считайте действующей обязанностью.",
                    due_at=due_at, impact=65, profile_score=profile_score,
                    match_quality=75 if change.is_verified else 45, verification_status=verification,
                    sources=[{"label": source_name, "url": document.document_url, "legal_change_id": str(change.id)}],
                    source_document_id=document.id, source_legal_change_id=change.id, now=now, past_due_is_urgent=False,
                )

        source = db.query(ProcurementSource).filter(ProcurementSource.slug == "eis-machine-readable").first()
        if source and source.is_enabled and source.access_status == "connected" and procurement_profile.okpd2_codes:
            notices = db.query(ProcurementNotice).filter(
                ProcurementNotice.source_id == source.id,
                ProcurementNotice.application_deadline.is_not(None),
                ProcurementNotice.application_deadline >= now,
            ).order_by(ProcurementNotice.application_deadline.asc()).limit(500).all()
            selected_codes = [str(code).strip() for code in procurement_profile.okpd2_codes or []]
            for notice in notices:
                if procurement_profile.procurement_law != "both" and notice.procurement_law != procurement_profile.procurement_law:
                    continue
                notice_codes = [str(code).strip() for code in notice.okpd2_codes or []]
                matched = [code for code in notice_codes if any(code == selected or code.startswith(selected + ".") for selected in selected_codes)]
                if not matched:
                    continue
                if business.region_territory_code and notice.region_code and notice.region_code != business.region_territory_code:
                    continue
                if procurement_profile.min_amount is not None and notice.initial_price is not None and notice.initial_price < procurement_profile.min_amount:
                    continue
                if procurement_profile.max_amount is not None and notice.initial_price is not None and notice.initial_price > procurement_profile.max_amount:
                    continue
                _upsert_signal(
                    db, business_id=business.id, dedup_key="procurement:" + str(notice.id),
                    signal_type="procurement", title="Подходящая закупка: " + notice.title,
                    what_happened=notice.title,
                    why_relevant="Совпадает ОКПД2: " + ", ".join(sorted(set(matched))) + ".",
                    recommended_action="Изучите извещение, документацию и требования заказчика. Решение об участии принимает пользователь.",
                    due_at=notice.application_deadline, impact=70, profile_score=profile_score,
                    match_quality=80, verification_status="source_data",
                    sources=[{"label": "ЕИС", "url": notice.notice_url, "purchase_number": notice.purchase_number}],
                    source_procurement_notice_id=notice.id, now=now,
                )

    deadlines = db.query(BusinessDeadline).filter(BusinessDeadline.business_id == business.id).all()
    for deadline in deadlines:
        _upsert_signal(
            db, business_id=business.id, dedup_key="deadline:" + str(deadline.id),
            signal_type="deadline", title=deadline.title,
            what_happened=deadline.description or deadline.title,
            why_relevant="Срок добавлен в календарь этого бизнеса.",
            recommended_action="Выполните задачу до указанного срока или измените её статус.",
            due_at=deadline.due_at, impact=50, profile_score=profile_score,
            match_quality=100, verification_status="verified" if deadline.is_verified else "unverified",
            sources=[{"label": deadline.source_label or "Задача бизнеса", "url": deadline.source_url, "deadline_id": str(deadline.id)}],
            source_deadline_id=deadline.id, now=now,
        )
    db.commit()
    return db.query(Signal).filter(Signal.business_id == business.id).order_by(
        Signal.significance.desc(), Signal.due_at.asc().nullslast(), Signal.created_at.desc()
    ).all()


def serialize_signal(signal: Signal) -> dict:
    return {
        "id": str(signal.id), "signal_type": signal.signal_type, "title": signal.title,
        "what_happened": signal.what_happened, "why_relevant": signal.why_relevant,
        "recommended_action": signal.recommended_action, "due_at": signal.due_at,
        "significance": signal.significance, "urgency_score": signal.urgency_score,
        "impact_score": signal.impact_score, "confidence": signal.confidence,
        "confidence_breakdown": signal.confidence_breakdown, "scoring_breakdown": signal.scoring_breakdown,
        "sources": signal.sources, "verification_status": signal.verification_status,
        "status": signal.status, "not_relevant_reason": signal.not_relevant_reason,
        "created_at": signal.created_at, "updated_at": signal.updated_at,
    }
