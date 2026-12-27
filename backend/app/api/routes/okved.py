import json
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import case, func, or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_csrf
from app.core.database import get_db
from app.models.business import Business, BusinessOkved, OkvedCode
from app.models.identity import User
from app.schemas.business import BusinessOkvedItem, BusinessOkvedUpdate, OkvedSearchResult
from app.services.okved_import import catalog_metadata, import_okved_rows, parse_okved_csv
from app.services.applicability import recalculate_applicability

logger = logging.getLogger(__name__)

router = APIRouter(tags=["OKVED"])
MAX_CATALOG_BYTES = 5 * 1024 * 1024
MIN_CATALOG_ROWS = 1000


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Требуются права администратора")


@router.get("/okved/catalog-status")
def okved_catalog_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    del user
    return {
        **catalog_metadata(),
        "records": db.query(func.count(OkvedCode.code)).scalar() or 0,
    }


@router.post("/okved/import")
async def upload_okved_catalog(
    request: Request,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    _require_admin(user)
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > MAX_CATALOG_BYTES:
        raise HTTPException(status_code=413, detail="Файл каталога превышает 5 МБ")
    raw = await request.body()
    if not raw or len(raw) > MAX_CATALOG_BYTES:
        raise HTTPException(status_code=413, detail="Файл пуст или превышает 5 МБ")
    try:
        rows = parse_okved_csv(raw)
        if len(rows) < MIN_CATALOG_ROWS:
            raise ValueError(f"Каталог неполный: найдено только {len(rows)} кодов")
        imported = import_okved_rows(db, rows)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Не удалось безопасно импортировать каталог") from exc
    return {"imported": imported, "total": len(rows)}


@router.get("/okved/search", response_model=list[OkvedSearchResult])
def search_okved(
    q: str = Query(min_length=1, max_length=120),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    del user
    term = q.strip()
    if not term:
        return []

    # A one-character query is useful for browsing the classifier hierarchy:
    # "1" should return every code beginning with 1 (10, 10.1, 11, ...).
    # Rank code-prefix matches ahead of name matches so broad queries stay useful.
    code_prefix = OkvedCode.code.ilike(f"{term}%")
    name_match = OkvedCode.name.ilike(f"%{term}%")
    return (
        db.query(OkvedCode)
        .filter(OkvedCode.is_active.is_(True), or_(code_prefix, name_match))
        .order_by(
            case((OkvedCode.code.ilike(term), 0), (code_prefix, 1), else_=2),
            OkvedCode.code.asc(),
        )
        .limit(100)
        .all()
    )


@router.get("/businesses/{business_id}/okved", response_model=list[BusinessOkvedItem])
def list_business_okved(
    business_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    business = db.query(Business).filter(
        Business.id == business_id, Business.owner_user_id == user.id
    ).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business profile not found")
    rows = (
        db.query(BusinessOkved, OkvedCode)
        .join(OkvedCode, OkvedCode.code == BusinessOkved.okved_code)
        .filter(BusinessOkved.business_id == business_id)
        .order_by(BusinessOkved.is_primary.desc(), BusinessOkved.okved_code.asc())
        .all()
    )
    return [
        {"code": link.okved_code, "name": code.name, "is_primary": link.is_primary}
        for link, code in rows
    ]


@router.put("/businesses/{business_id}/okved", response_model=list[BusinessOkvedItem])
def replace_business_okved(
    business_id: UUID,
    payload: BusinessOkvedUpdate,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    business = db.query(Business).filter(
        Business.id == business_id, Business.owner_user_id == user.id
    ).with_for_update().first()
    if not business:
        raise HTTPException(status_code=404, detail="Business profile not found")

    requested_codes = payload.codes
    catalog_rows = db.query(OkvedCode).filter(
        OkvedCode.code.in_(requested_codes), OkvedCode.is_active.is_(True)
    ).all() if requested_codes else []
    by_code = {item.code: item for item in catalog_rows}
    missing = [code for code in requested_codes if code not in by_code]
    if missing:
        raise HTTPException(status_code=422, detail=f"Неизвестные или неактивные коды: {', '.join(missing)}")

    try:
        # Locking the business row above serializes concurrent edits for this profile.
        db.query(BusinessOkved).filter(
            BusinessOkved.business_id == business_id
        ).delete(synchronize_session=False)
        db.add_all([
            BusinessOkved(
                business_id=business_id,
                okved_code=code,
                is_primary=(index == 0),
            )
            for index, code in enumerate(requested_codes)
        ])

        # SessionLocal uses autoflush=False, so explicitly flush and verify the
        # exact replacement set before acknowledging the save to the client.
        db.flush()
        persisted = db.query(BusinessOkved).filter(
            BusinessOkved.business_id == business_id
        ).all()
        persisted_codes = {item.okved_code for item in persisted}
        if persisted_codes != set(requested_codes) or len(persisted) != len(requested_codes):
            raise RuntimeError("The persisted OKVED set does not match the requested set")

        recalculate_applicability(db, business_ids=[business_id])
        db.commit()

        # Read back after commit; the API must never report success for an
        # update that was not visible from a fresh transaction.
        confirmed = db.query(BusinessOkved).filter(
            BusinessOkved.business_id == business_id
        ).all()
        confirmed_codes = {item.okved_code for item in confirmed}
        if confirmed_codes != set(requested_codes) or len(confirmed) != len(requested_codes):
            raise RuntimeError("The committed OKVED set could not be confirmed")

        logger.info(
            "Business OKVED saved: business_id=%s requested=%s persisted=%s",
            business_id, len(requested_codes), len(confirmed),
        )
        return [
            {
                "code": code,
                "name": by_code[code].name,
                "is_primary": index == 0,
            }
            for index, code in enumerate(requested_codes)
        ]
    except Exception as exc:
        db.rollback()
        logger.exception("Failed to persist business OKVED: business_id=%s", business_id)
        raise HTTPException(
            status_code=500,
            detail="Не удалось подтвердить сохранение видов деятельности. Изменения отменены; попробуйте ещё раз.",
        ) from exc
