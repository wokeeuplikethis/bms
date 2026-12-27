from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_csrf
from app.core.database import get_db
from app.models.identity import User
from app.models.okpd2 import Okpd2Code
from app.services.okpd2_import import catalog_metadata, import_okpd2_csv, import_okpd2_xlsx_supplement, sync_okpd2_tzv_supplement

router = APIRouter(prefix="/okpd2", tags=["OKPD2"])
MAX_CATALOG_BYTES = 10 * 1024 * 1024


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Требуются права администратора")


@router.get("/catalog-status")
def okpd2_catalog_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    del user
    return catalog_metadata(db)


@router.get("/search")
def search_okpd2(
    q: str = Query(min_length=2, max_length=120),
    limit: int = Query(default=30, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    del user
    term = q.strip()
    if len(term) < 2:
        return []
    return [
        {"code": item.code, "name": item.name, "parent_code": item.parent_code, "level": item.level}
        for item in db.query(Okpd2Code).filter(
            Okpd2Code.is_active.is_(True),
            or_(Okpd2Code.code.ilike(f"{term}%"), Okpd2Code.name.ilike(f"%{term}%")),
        ).order_by(Okpd2Code.code.asc()).limit(limit).all()
    ]


@router.post("/sync-official")
def sync_official_okpd2_supplement(
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    _require_admin(user)
    try:
        imported = sync_okpd2_tzv_supplement(db)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail="Не удалось получить справочник с официального сайта Росстата") from exc
    return {"imported": imported, **catalog_metadata(db)}


@router.post("/import")
async def upload_okpd2_catalog(
    request: Request,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    _require_admin(user)
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > MAX_CATALOG_BYTES:
        raise HTTPException(status_code=413, detail="Файл каталога превышает 10 МБ")
    raw = await request.body()
    if not raw or len(raw) > MAX_CATALOG_BYTES:
        raise HTTPException(status_code=413, detail="Файл пуст или превышает 5 МБ")
    try:
        content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if content_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" or raw.startswith(b"PK\\x03\\x04"):
            imported = import_okpd2_xlsx_supplement(db, raw)
        else:
            imported = import_okpd2_csv(db, raw)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Не удалось безопасно импортировать каталог ОКПД2") from exc
    return {"imported": imported, **catalog_metadata(db)}
