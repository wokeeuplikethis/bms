from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_csrf
from app.core.database import get_db
from app.models.applicability import ApplicabilityResult, ApplicabilityRule
from app.models.identity import User
from app.models.territory import Territory
from app.services.audit import record_admin_audit
from app.services.oktmo_import import sync_territory_catalog_from_github
from app.services.applicability import recalculate_applicability

router = APIRouter(prefix="/applicability", tags=["applicability"])


def _require_admin(user: User) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Требуются права администратора")


class ApplicabilityRulePayload(BaseModel):
    slug: str = Field(min_length=3, max_length=100, pattern=r"^[a-z0-9][a-z0-9-]+$")
    topic: str = Field(min_length=2, max_length=120)
    conditions: dict = Field(default_factory=dict)
    include_terms: list[str] = Field(default_factory=list, max_length=100)
    exclude_terms: list[str] = Field(default_factory=list, max_length=100)
    weight: int = Field(default=50, ge=0, le=100)
    explanation: str = Field(min_length=10, max_length=3000)
    is_active: bool = True

    @model_validator(mode="after")
    def validate_condition_keys(self):
        allowed = {
            "legal_forms", "okved_prefixes", "okpd2_prefixes", "tax_regimes",
            "has_employees", "procurement_participation", "procurement_laws",
            "region_codes", "municipality_codes", "country_codes",
        }
        unknown = set(self.conditions) - allowed
        if unknown:
            raise ValueError("Неизвестные признаки профиля: " + ", ".join(sorted(unknown)))
        return self


def _rule_payload(rule: ApplicabilityRule, affected_businesses: int = 0) -> dict:
    return {
        "id": str(rule.id), "slug": rule.slug, "topic": rule.topic,
        "conditions": rule.conditions or {}, "include_terms": rule.include_terms or [],
        "exclude_terms": rule.exclude_terms or [], "weight": rule.weight,
        "explanation": rule.explanation, "version": rule.version,
        "is_active": rule.is_active, "affected_businesses": affected_businesses,
        "updated_at": rule.updated_at,
    }


@router.get("/rules")
def list_applicability_rules(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_admin(user)
    rules = db.query(ApplicabilityRule).order_by(ApplicabilityRule.topic, ApplicabilityRule.slug).all()
    result = []
    for rule in rules:
        affected = db.query(func.count(func.distinct(ApplicabilityResult.business_id))).filter(
            ApplicabilityResult.matched_rules.contains([{"slug": rule.slug}])
        ).scalar() or 0
        result.append(_rule_payload(rule, int(affected)))
    return result


@router.post("/rules", status_code=201)
def create_applicability_rule(payload: ApplicabilityRulePayload, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    _require_admin(user)
    if db.query(ApplicabilityRule.id).filter(ApplicabilityRule.slug == payload.slug).first():
        raise HTTPException(status_code=409, detail="Правило с таким кодом уже существует")
    rule = ApplicabilityRule(**payload.model_dump(), version=1)
    db.add(rule)
    db.flush()
    recalculate_applicability(db)
    record_admin_audit(db, user.id, "applicability_rule.created", "applicability_rule", str(rule.id), payload.model_dump())
    db.commit()
    db.refresh(rule)
    return _rule_payload(rule)


@router.patch("/rules/{rule_id}")
def update_applicability_rule(rule_id: UUID, payload: ApplicabilityRulePayload, user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    _require_admin(user)
    rule = db.query(ApplicabilityRule).filter(ApplicabilityRule.id == rule_id).first()
    if rule is None:
        raise HTTPException(status_code=404, detail="Правило не найдено")
    duplicate = db.query(ApplicabilityRule.id).filter(ApplicabilityRule.slug == payload.slug, ApplicabilityRule.id != rule.id).first()
    if duplicate:
        raise HTTPException(status_code=409, detail="Правило с таким кодом уже существует")
    before = {
        "slug": rule.slug, "topic": rule.topic, "conditions": rule.conditions,
        "include_terms": rule.include_terms, "exclude_terms": rule.exclude_terms,
        "weight": rule.weight, "explanation": rule.explanation, "is_active": rule.is_active,
    }
    for key, value in payload.model_dump().items():
        setattr(rule, key, value)
    rule.version += 1
    db.flush()
    recalculate_applicability(db)
    record_admin_audit(db, user.id, "applicability_rule.updated", "applicability_rule", str(rule.id), {"before": before, "after": payload.model_dump(), "version": rule.version})
    db.commit()
    db.refresh(rule)
    return _rule_payload(rule)


@router.get("/territories")
def search_territories(
    q: str = Query(default="", max_length=120),
    level: str | None = Query(default=None, pattern="^(country|region|municipality)$"),
    parent_code: str | None = Query(default=None, max_length=32),
    limit: int = Query(default=50, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    del user
    query = db.query(Territory).filter(Territory.is_active.is_(True))
    if level:
        query = query.filter(Territory.level == level)
    if parent_code:
        query = query.filter(Territory.parent_code == parent_code)
    term = q.strip()
    if term:
        query = query.filter(Territory.code.ilike(f"{term}%") | Territory.name.ilike(f"%{term}%"))
    return [{"code": row.code, "name": row.name, "level": row.level, "parent_code": row.parent_code}
            for row in query.order_by(Territory.name).limit(limit).all()]


@router.get("/territories/status")
def territory_catalog_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    del user
    rows = db.query(Territory.level, func.count(Territory.code)).filter(
        Territory.is_active.is_(True)
    ).group_by(Territory.level).all()
    last_updated = db.query(func.max(Territory.updated_at)).filter(
        Territory.level.in_(["region", "municipality"])
    ).scalar()
    return {
        "source": "Росстат · ОКТМО и ОКАТО",
        "source_url": "https://rosstat.gov.ru/opendata/7708234640-oktmo",
        "okato_source_url": "https://rosstat.gov.ru/opendata/7708234640-okato",
        "counts": {level: count for level, count in rows},
        "last_updated_at": last_updated,
        "automatic_updates": True,
        "update_schedule": "Ежедневно в 05:00 UTC",
    }



@router.post("/territories/sync")
def sync_territories(
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    _require_admin(user)
    try:
        result = sync_territory_catalog_from_github(db)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail="Не удалось получить и применить проверенную версию территориального справочника") from exc
    record_admin_audit(db, user.id, "territories.synced", "territories", None, result)
    db.commit()
    return result
