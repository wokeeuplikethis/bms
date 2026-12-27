from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.business import Business
from app.models.identity import User
from app.models.legal_text import LegalChange
from app.models.legislation import LawSource, LegalDocument
from app.models.procurement import ProcurementProfile
from app.models.procurement_data import ProcurementNotice, ProcurementSource
from app.services.risk_assessment import classify_notice_deadline, source_freshness

router = APIRouter(prefix="/risks", tags=["business risk monitoring"])


@router.get("/businesses/{business_id}")
def get_business_risks(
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

    profile = db.query(ProcurementProfile).filter(
        ProcurementProfile.business_id == business.id
    ).first()
    source = db.query(ProcurementSource).filter(
        ProcurementSource.slug == "eis-machine-readable"
    ).first()
    now = datetime.now(timezone.utc)
    today = now.astimezone(ZoneInfo("Europe/Moscow")).date()
    items: list[dict] = []
    data_gaps: list[str] = []

    profile_ready = bool(profile and profile.okpd2_codes)
    if not profile_ready:
        data_gaps.append("Не выбраны коды ОКПД2 в профиле закупок.")
        items.append({
            "id": "profile-okpd2-missing",
            "kind": "monitoring_gap",
            "severity": "medium",
            "title": "Профиль закупок заполнен не полностью",
            "description": "Без кодов ОКПД2 система не может надёжно сопоставлять извещения с вашим бизнесом.",
            "action": "Добавьте подходящие коды ОКПД2 в профиле закупок.",
            "source_url": None,
            "effective_from": None,
            "verification_state": "not_applicable",
            "match_reasons": ["В профиле отсутствуют коды ОКПД2."],
        })

    connected = bool(source and source.is_enabled and source.access_status == "connected")
    freshness = source_freshness(source.last_success_at if source else None, now)
    if not connected:
        data_gaps.append("ЕИС не подключена: реальные извещения не поступают.")
        items.append({
            "id": "eis-not-connected",
            "kind": "source_gap",
            "severity": "high",
            "title": "Мониторинг закупок ЕИС не активен",
            "description": "Без регистрации получателя и официального доступа система не видит актуальные извещения и не может предупреждать о сроках подачи.",
            "action": "Завершите регистрацию получателя ЕИС через ЕСИА и настройте официальный сервис getDocsIP или getDocsLE для вашей организационной формы.",
            "source_url": "https://zakupki.gov.ru/",
            "effective_from": None,
            "verification_state": "not_applicable",
            "match_reasons": ["Источник ЕИС отключён или доступ ещё не подтверждён."],
        })
    elif freshness in {"never", "stale", "aging"}:
        data_gaps.append("Данные ЕИС устарели или давно не обновлялись.")
        items.append({
            "id": "eis-data-stale",
            "kind": "source_freshness",
            "severity": "high" if freshness == "stale" or freshness == "never" else "medium",
            "title": "Проверьте актуальность данных ЕИС",
            "description": "Последняя успешная синхронизация была более суток назад." if freshness == "aging" else "Последняя успешная синхронизация отсутствует или была более 72 часов назад.",
            "action": "Проверьте доступность источника и запустите синхронизацию после восстановления доступа.",
            "source_url": "https://zakupki.gov.ru/",
            "effective_from": None,
            "verification_state": "not_applicable",
            "match_reasons": [f"Состояние источника: {freshness}."],
        })

    laws = {"44_fz", "223_fz"}
    if profile and profile.procurement_law in {"44_fz", "223_fz"}:
        laws = {profile.procurement_law}
    legal_conditions = []
    if "44_fz" in laws:
        legal_conditions.append(LegalDocument.title.ilike("%44-ФЗ%"))
    if "223_fz" in laws:
        legal_conditions.append(LegalDocument.title.ilike("%223-ФЗ%"))

    if legal_conditions:
        changes = db.query(
            LegalChange, LegalDocument, LawSource.name.label("source_name")
        ).join(
            LegalDocument, LegalDocument.id == LegalChange.document_id
        ).join(
            LawSource, LawSource.id == LegalDocument.source_id
        ).filter(
            LegalDocument.document_type == "normative_base_text",
            or_(*legal_conditions),
        ).order_by(
            LegalChange.is_verified.desc(),
            LegalChange.effective_from.asc().nullslast(),
            LegalChange.detected_at.desc(),
        ).limit(30).all()

        for change, document, source_name in changes:
            future = bool(change.effective_from and change.effective_from > today)
            if change.is_verified:
                severity = "medium" if future else "low"
                title = "Подготовьтесь к будущему изменению" if future else "Проверьте влияние подтверждённого изменения"
                state = "verified"
                action = "Сверьте изменение с действующими и планируемыми заявками/контрактами. Автоматическая оценка не заменяет юридическую проверку конкретной закупки."
            else:
                severity = "info"
                title = "Изменение ожидает юридической проверки"
                state = "unverified"
                action = "Не используйте автоматическое сравнение как подтверждённое требование. Дождитесь проверки администратором и сверьтесь с первоисточником."
            excerpt = change.summary or change.after_text or change.before_text or "Обнаружено изменение текста нормативного акта."
            items.append({
                "id": "legal-change-" + str(change.id),
                "kind": "legal_change",
                "severity": severity,
                "title": title + ": " + document.title,
                "description": excerpt[:1200],
                "action": action,
                "source_url": document.document_url,
                "effective_from": change.effective_from,
                "verification_state": state,
                "source_name": source_name,
                "section_path": change.section_path,
                "match_reasons": ["Закон входит в выбранный профиль закупок: " + (profile.procurement_law if profile else "44-ФЗ и 223-ФЗ")],
            })

    if connected and profile_ready:
        notice_query = db.query(ProcurementNotice).filter(
            ProcurementNotice.source_id == source.id,
            ProcurementNotice.application_deadline.is_not(None),
            ProcurementNotice.application_deadline >= now,
        )
        if profile.procurement_law != "both":
            notice_query = notice_query.filter(ProcurementNotice.procurement_law == profile.procurement_law)
        if profile.min_amount is not None:
            notice_query = notice_query.filter(ProcurementNotice.initial_price >= profile.min_amount)
        if profile.max_amount is not None:
            notice_query = notice_query.filter(ProcurementNotice.initial_price <= profile.max_amount)
        notices = notice_query.order_by(ProcurementNotice.application_deadline.asc()).limit(500).all()
        wanted = [str(code).strip() for code in profile.okpd2_codes or []]
        for notice in notices:
            notice_codes = {str(code).strip() for code in notice.okpd2_codes or []}
            matched = sorted(code for code in notice_codes if any(code == selected or code.startswith(selected + ".") for selected in wanted))
            if not matched:
                continue
            severity = classify_notice_deadline(notice.application_deadline, now)
            if not severity:
                continue
            hours_left = max(0, int((notice.application_deadline - now).total_seconds() // 3600))
            items.append({
                "id": "deadline-" + str(notice.id),
                "kind": "procurement_deadline",
                "severity": severity,
                "title": "Скоро заканчивается подача заявки",
                "description": notice.title,
                "action": "Проверьте документацию, требования заказчика и возможность подачи заявки. До срока осталось около " + str(hours_left) + " ч.",
                "source_url": notice.notice_url,
                "effective_from": notice.application_deadline,
                "verification_state": "source_data",
                "source_name": "ЕИС",
                "section_path": notice.purchase_number,
                "match_reasons": ["Совпадает ОКПД2: " + ", ".join(matched)],
            })

    order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
    items.sort(key=lambda item: (order.get(item["severity"], 9), str(item.get("effective_from") or "")))
    return {
        "items": items[:100],
        "data_gaps": data_gaps,
        "summary": {
            "total": len(items),
            "urgent": sum(1 for item in items if item["severity"] in {"critical", "high"}),
            "legal_changes": sum(1 for item in items if item["kind"] == "legal_change"),
            "procurement_deadlines": sum(1 for item in items if item["kind"] == "procurement_deadline"),
            "source_connected": connected,
            "profile_configured": profile_ready,
        },
        "assessment_at": now,
        "disclaimer": "Это детерминированные сигналы мониторинга по доступным данным, а не юридическое заключение. Непроверенные изменения явно помечены.",
    }
