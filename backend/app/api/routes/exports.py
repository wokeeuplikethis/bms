import csv
import io
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.business import Business, BusinessOkved
from app.models.identity import User
from app.models.legal_text import LegalChange
from app.models.legislation import LawSource, LegalDocument
from app.models.procurement import ProcurementProfile
from app.models.procurement_data import ProcurementNotice, ProcurementSource
from app.services.business_relevance import match_business_document
from app.api.routes.risks import get_business_risks

router = APIRouter(prefix="/exports", tags=["business exports"])


def _safe_cell(value):
    if value is None:
        return ""
    text = str(value).replace("\x00", "")
    if text.startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


@router.get("/businesses/{business_id}/weekly.csv")
def export_weekly_digest(
    business_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    business = db.query(Business).filter(
        Business.id == business_id,
        Business.owner_user_id == user.id,
    ).first()
    if business is None:
        raise HTTPException(status_code=404, detail="Business profile not found")

    now = datetime.now(timezone.utc)
    since = now - timedelta(days=7)
    rows: list[list[str]] = [
        ["Раздел", "Дата", "Название", "Статус проверки", "Основание / совпадение", "Краткое содержание / действие", "Первоисточник"]
    ]

    okved_codes = [
        row[0] for row in db.query(BusinessOkved.okved_code)
        .filter(BusinessOkved.business_id == business.id).all()
    ]
    publications = db.query(
        LegalDocument, LawSource.name.label("source_name")
    ).join(
        LawSource, LawSource.id == LegalDocument.source_id
    ).filter(
        LegalDocument.document_type != "normative_base_text",
        or_(LegalDocument.published_at >= since, LegalDocument.first_seen_at >= since),
    ).order_by(LegalDocument.published_at.desc().nullslast()).limit(500).all()
    for document, source_name in publications:
        relevance = match_business_document(
            document.title, document.summary, okved_codes,
            business.tax_regime, business.municipality,
        )
        if not relevance:
            continue
        rows.append([
            "Публикация",
            (document.published_at or document.first_seen_at).isoformat(),
            document.title,
            document.legal_status,
            relevance.get("relevance_reason", ""),
            document.summary or "",
            document.document_url,
        ])

    profile = db.query(ProcurementProfile).filter(
        ProcurementProfile.business_id == business.id
    ).first()
    if profile:
        laws = {"44_fz", "223_fz"} if profile.procurement_law == "both" else {profile.procurement_law}
        conditions = []
        if "44_fz" in laws:
            conditions.append(LegalDocument.title.ilike("%44-ФЗ%"))
        if "223_fz" in laws:
            conditions.append(LegalDocument.title.ilike("%223-ФЗ%"))
        if conditions:
            changes = db.query(
                LegalChange, LegalDocument, LawSource.name.label("source_name")
            ).join(
                LegalDocument, LegalDocument.id == LegalChange.document_id
            ).join(
                LawSource, LawSource.id == LegalDocument.source_id
            ).filter(
                LegalDocument.document_type == "normative_base_text",
                LegalChange.detected_at >= since,
                or_(*conditions),
            ).order_by(LegalChange.detected_at.desc()).limit(300).all()
            for change, document, source_name in changes:
                rows.append([
                    "Изменение законодательства",
                    change.detected_at.isoformat(),
                    document.title + " · " + change.section_path,
                    "Проверено" if change.is_verified else "Ожидает проверки",
                    change.change_type,
                    change.summary or change.after_text or change.before_text or "",
                    document.document_url,
                ])

        source = db.query(ProcurementSource).filter(
            ProcurementSource.slug == "eis-machine-readable"
        ).first()
        if source and source.is_enabled and source.access_status == "connected" and profile.okpd2_codes:
            notices = db.query(ProcurementNotice).filter(
                ProcurementNotice.source_id == source.id,
                ProcurementNotice.published_at >= since,
            ).order_by(ProcurementNotice.published_at.desc()).limit(1000).all()
            wanted = {str(code).strip() for code in profile.okpd2_codes}
            for notice in notices:
                matched = sorted(wanted.intersection({str(code).strip() for code in notice.okpd2_codes or []}))
                if not matched:
                    continue
                rows.append([
                    "Закупка",
                    (notice.published_at or notice.fetched_at).isoformat(),
                    notice.title,
                    notice.status,
                    "ОКПД2: " + ", ".join(matched),
                    "Заказчик: " + (notice.customer_name or "не указан") + "; цена: " + (str(notice.initial_price) if notice.initial_price is not None else "не указана") + "; срок подачи: " + (notice.application_deadline.isoformat() if notice.application_deadline else "не указан"),
                    notice.notice_url,
                ])

    risk_feed = get_business_risks(business_id, user, db)
    for item in risk_feed.get("items", []):
        rows.append([
            "Сигнал мониторинга",
            str(item.get("effective_from") or risk_feed["assessment_at"].isoformat()),
            item.get("title", ""),
            item.get("verification_state", ""),
            "; ".join(item.get("match_reasons") or []),
            item.get("action", ""),
            item.get("source_url", "") or "",
        ])

    output = io.StringIO()
    writer = csv.writer(output, delimiter=";", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    writer.writerow(["BMS — недельный дайджест", "Период", since.date().isoformat(), now.date().isoformat()])
    for row in rows:
        writer.writerow([_safe_cell(cell) for cell in row])
    content = "\ufeff" + output.getvalue()
    filename = "bms-weekly-digest-" + now.date().isoformat() + ".csv"
    return StreamingResponse(
        iter([content]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="' + filename + '"'},
    )
