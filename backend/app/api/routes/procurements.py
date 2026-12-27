from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.business import Business
from app.models.identity import User
from app.models.procurement import ProcurementProfile
from app.models.procurement_data import ProcurementNotice, ProcurementSource

router = APIRouter(prefix="/procurements", tags=["procurement monitoring"])


def _money(value):
    return float(value) if value is not None else None


@router.get("/status")
def procurement_status(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    source = db.query(ProcurementSource).filter(
        ProcurementSource.slug == "eis-machine-readable"
    ).first()
    if source is None:
        return {
            "source": "ЕИС",
            "access_status": "not_configured",
            "connected": False,
            "notice_count": 0,
            "last_checked_at": None,
            "last_success_at": None,
            "last_error": None,
            "message": "Источник ЕИС ещё не зарегистрирован в системе.",
        }
    count = db.query(ProcurementNotice).filter(
        ProcurementNotice.source_id == source.id
    ).count()
    return {
        "source": source.name,
        "access_status": source.access_status,
        "connected": source.access_status == "connected" and source.is_enabled,
        "notice_count": count,
        "last_checked_at": source.last_checked_at,
        "last_success_at": source.last_success_at,
        "last_error": source.last_error,
        "message": (
            "Данные ЕИС подключены."
            if source.access_status == "connected" and source.is_enabled
            else "Для автоматического получения машиночитаемых данных требуется регистрация получателя в ЕИС через ЕСИА и настройка доступа."
        ),
    }


@router.get("/businesses/{business_id}/notices")
def list_business_notices(
    business_id: UUID,
    limit: int = Query(default=50, ge=1, le=100),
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
    if profile is None or profile.participation_status not in {"planning", "participating"}:
        return {
            "items": [],
            "profile_configured": False,
            "source_status": procurement_status(user, db),
            "message": "Укажите в профиле, планируете ли вы участвовать в закупках. Пока это не указано, закупочные предложения не включаются в мониторинг.",
        }
    if not profile.okpd2_codes:
        return {
            "items": [],
            "profile_configured": False,
            "source_status": procurement_status(user, db),
            "message": "Добавьте коды ОКПД2, чтобы подбирать закупки по предмету вашей деятельности.",
        }

    source = db.query(ProcurementSource).filter(
        ProcurementSource.slug == "eis-machine-readable"
    ).first()
    if source is None:
        return {
            "items": [],
            "profile_configured": True,
            "source_status": procurement_status(user, db),
            "message": "Источник ЕИС ещё не зарегистрирован.",
        }

    now = datetime.now(timezone.utc)
    query = db.query(ProcurementNotice).filter(
        ProcurementNotice.source_id == source.id,
    )
    if profile.procurement_law != "both":
        query = query.filter(ProcurementNotice.procurement_law == profile.procurement_law)
    if business.region_territory_code:
        query = query.filter(
            (ProcurementNotice.region_code == business.region_territory_code)
            | ProcurementNotice.region_code.is_(None)
        )
    rows = query.order_by(
        ProcurementNotice.application_deadline.asc().nullslast(),
        ProcurementNotice.published_at.desc().nullslast(),
    ).limit(1000).all()

    wanted_codes = [str(code).strip() for code in profile.okpd2_codes if str(code).strip()]
    items = []
    for notice in rows:
        notice_codes = {str(code).strip() for code in (notice.okpd2_codes or []) if str(code).strip()}
        matched_codes = sorted(code for code in notice_codes if any(code == selected or code.startswith(selected + ".") for selected in wanted_codes))
        if not matched_codes:
            continue
        if notice.application_deadline and notice.application_deadline < now:
            continue
        if profile.min_amount is not None and notice.initial_price is not None and notice.initial_price < profile.min_amount:
            continue
        if profile.max_amount is not None and notice.initial_price is not None and notice.initial_price > profile.max_amount:
            continue

        score = 55
        reasons = [f"Совпадает ОКПД2: {', '.join(matched_codes)}"]
        if business.region_code and notice.region_code == business.region_code:
            score += 25
            reasons.append("Совпадает регион бизнеса")
        if notice.initial_price is not None:
            if (profile.min_amount is None or notice.initial_price >= profile.min_amount) and (
                profile.max_amount is None or notice.initial_price <= profile.max_amount
            ):
                score += 15
                reasons.append("Цена входит в ваш диапазон")
        if profile.procurement_law == "both" or notice.procurement_law == profile.procurement_law:
            score += 5
        items.append({
            "id": str(notice.id),
            "purchase_number": notice.purchase_number,
            "procurement_law": notice.procurement_law,
            "title": notice.title,
            "description": notice.description,
            "customer_name": notice.customer_name,
            "customer_inn": notice.customer_inn,
            "region_code": notice.region_code,
            "okpd2_codes": notice.okpd2_codes or [],
            "matched_okpd2_codes": matched_codes,
            "initial_price": _money(notice.initial_price),
            "currency": notice.currency,
            "published_at": notice.published_at,
            "application_deadline": notice.application_deadline,
            "status": notice.status,
            "notice_url": notice.notice_url,
            "match_score": score,
            "match_reasons": reasons,
            "fetched_at": notice.fetched_at,
        })

    items.sort(key=lambda item: (-item["match_score"], item["application_deadline"] or datetime.max.replace(tzinfo=timezone.utc)))
    checked_at = source.last_success_at
    stale = checked_at is None or checked_at < now - timedelta(hours=24)
    return {
        "items": items[:limit],
        "profile_configured": True,
        "source_status": {
            "source": source.name,
            "access_status": source.access_status,
            "connected": source.access_status == "connected" and source.is_enabled,
            "notice_count": len(rows),
            "last_checked_at": source.last_checked_at,
            "last_success_at": source.last_success_at,
            "stale": stale,
            "last_error": source.last_error,
        },
        "message": (
            "Источник не подключён: отображаются только сохранённые данные."
            if not source.is_enabled or source.access_status != "connected"
            else "Нет активных закупок, совпадающих с вашим профилем."
        ) if not items else None,
    }
