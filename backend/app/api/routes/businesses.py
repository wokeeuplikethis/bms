from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.api.deps import get_current_user, require_csrf
from app.core.database import get_db
from app.models.business import Business
from app.models.identity import User
from app.schemas.business import BusinessCreate, BusinessResponse, BusinessUpdate

router = APIRouter(prefix="/businesses", tags=["business profiles"])

@router.get("", response_model=list[BusinessResponse])
def list_businesses(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(Business).filter(Business.owner_user_id == user.id).order_by(Business.created_at.desc()).all()

@router.post("", response_model=BusinessResponse, status_code=201)
def create_business(payload: BusinessCreate, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    business = Business(owner_user_id=user.id, **payload.model_dump())
    db.add(business)
    db.commit()
    db.refresh(business)
    return business

@router.get("/{business_id}", response_model=BusinessResponse)
def get_business(business_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    business = db.query(Business).filter(Business.id == business_id, Business.owner_user_id == user.id).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business profile not found")
    return business

@router.patch("/{business_id}", response_model=BusinessResponse)
def update_business(business_id: UUID, payload: BusinessUpdate, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    business = db.query(Business).filter(Business.id == business_id, Business.owner_user_id == user.id).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business profile not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(business, key, value)
    db.commit()
    db.refresh(business)
    return business
