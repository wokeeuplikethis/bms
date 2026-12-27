import json
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_csrf
from app.core.database import get_db
from app.models.business import Business, BusinessOkved, OkvedCode
from app.models.identity import User
from app.schemas.business import BusinessOkvedItem, BusinessOkvedUpdate, OkvedSearchResult
from app.services.okved_import import catalog_metadata, import_okved_rows, parse_okved_csv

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
    q: str = Query(min_length=2, max_length=120),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    del user
    term = q.strip()
    if len(term) < 2:
        return []
    return (
        db.query(OkvedCode)
        .filter(
            OkvedCode.is_active.is_(True),
            or_(OkvedCode.code.ilike(f"{term}%"), OkvedCode.name.ilike(f"%{term}%")),
        )
        .order_by(OkvedCode.code.asc())
        .limit(30)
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
    ).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business profile not found")
    if not payload.codes:
        db.query(BusinessOkved).filter(BusinessOkved.business_id == business_id).delete()
        db.commit()
        return []

    codes = db.query(OkvedCode).filter(
        OkvedCode.code.in_(payload.codes), OkvedCode.is_active.is_(True)
    ).all()
    by_code = {item.code: item for item in codes}
    missing = [code for code in payload.codes if code not in by_code]
    if missing:
        raise HTTPException(status_code=422, detail=f"Неизвестные или неактивные коды: {', '.join(missing)}")

    db.query(BusinessOkved).filter(BusinessOkved.business_id == business_id).delete()
    db.add_all([
        BusinessOkved(business_id=business_id, okved_code=code, is_primary=(index == 0))
        for index, code in enumerate(payload.codes)
    ])
    db.commit()
    return [
        {"code": code, "name": by_code[code].name, "is_primary": index == 0}
        for index, code in enumerate(payload.codes)
    ]
