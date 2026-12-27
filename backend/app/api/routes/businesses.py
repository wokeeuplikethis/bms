from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.api.deps import get_current_user, require_csrf
from app.core.database import get_db
from app.models.business import Business
from app.models.procurement import ProcurementProfile
from app.models.okpd2 import Okpd2Code, Okpd2CatalogMeta
from app.models.identity import User
from app.schemas.business import BusinessCreate, BusinessResponse, BusinessUpdate
from app.schemas.procurement import ProcurementProfilePayload, ProcurementProfileResponse
from app.services.applicability import recalculate_applicability

router = APIRouter(prefix="/businesses", tags=["business profiles"])

@router.get("", response_model=list[BusinessResponse])
def list_businesses(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(Business).filter(Business.owner_user_id == user.id).order_by(Business.created_at.desc()).all()

@router.post("", response_model=BusinessResponse, status_code=201)
def create_business(payload: BusinessCreate, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    business = Business(owner_user_id=user.id, **payload.model_dump())
    db.add(business)
    db.flush()
    # A newly created business must immediately receive applicability results
    # for documents that were already ingested.
    recalculate_applicability(db, business_ids=[business.id])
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
    db.flush()
    recalculate_applicability(db, business_ids=[business.id])
    db.commit()
    db.refresh(business)
    return business



@router.get("/{business_id}/procurement-profile", response_model=ProcurementProfileResponse)
def get_procurement_profile(
    business_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    business = db.query(Business).filter(
        Business.id == business_id,
        Business.owner_user_id == user.id,
    ).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business profile not found")
    profile = db.query(ProcurementProfile).filter(
        ProcurementProfile.business_id == business.id
    ).first()
    if not profile:
        return ProcurementProfileResponse(
            business_id=business.id,
            okpd2_codes=[],
            procurement_law="both",
            participation_status="unknown",
            min_amount=None,
            max_amount=None,
            experience_years=None,
        )
    return ProcurementProfileResponse(
        business_id=business.id,
        okpd2_codes=profile.okpd2_codes or [],
        procurement_law=profile.procurement_law,
        participation_status=profile.participation_status,
        min_amount=profile.min_amount,
        max_amount=profile.max_amount,
        experience_years=profile.experience_years,
    )


@router.put("/{business_id}/procurement-profile", response_model=ProcurementProfileResponse)
def save_procurement_profile(
    business_id: UUID,
    payload: ProcurementProfilePayload,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    business = db.query(Business).filter(
        Business.id == business_id,
        Business.owner_user_id == user.id,
    ).first()
    if not business:
        raise HTTPException(status_code=404, detail="Business profile not found")
    profile = db.query(ProcurementProfile).filter(
        ProcurementProfile.business_id == business.id
    ).first()
    catalog_meta = db.get(Okpd2CatalogMeta, 1)
    is_supplement_only = bool(catalog_meta and catalog_meta.source_version and catalog_meta.source_version.startswith("ТЗВ-"))
    active_catalog = {row[0] for row in db.query(Okpd2Code.code).filter(Okpd2Code.is_active.is_(True)).all()}
    if active_catalog and not is_supplement_only:
        unknown_codes = sorted(set(payload.okpd2_codes) - active_catalog)
        if unknown_codes:
            raise HTTPException(status_code=422, detail="В профиле указаны коды ОКПД2, отсутствующие в актуальном каталоге: " + ", ".join(unknown_codes[:10]))
    values = payload.model_dump()
    if profile is None:
        profile = ProcurementProfile(business_id=business.id, **values)
        db.add(profile)
    else:
        for key, value in values.items():
            setattr(profile, key, value)
    db.flush()
    recalculate_applicability(db, business_ids=[business.id])
    db.commit()
    db.refresh(profile)
    return ProcurementProfileResponse(
        business_id=business.id,
        okpd2_codes=profile.okpd2_codes or [],
        procurement_law=profile.procurement_law,
        participation_status=profile.participation_status,
        min_amount=profile.min_amount,
        max_amount=profile.max_amount,
        experience_years=profile.experience_years,
    )
