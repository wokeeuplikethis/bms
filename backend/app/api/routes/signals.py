from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_csrf
from app.core.database import get_db
from app.models.business import Business
from app.models.identity import User
from app.models.signals import BusinessDeadline, Signal
from app.models.procurement import ProcurementProfile
from app.models.procurement_data import ProcurementSource
from app.services.audit import record_admin_audit
from app.services.signals import materialize_business_signals, serialize_signal

router = APIRouter(tags=["signals"])


def _owned_business(db: Session, business_id: UUID, user: User) -> Business:
    business = db.query(Business).filter(
        Business.id == business_id,
        Business.owner_user_id == user.id,
    ).first()
    if business is None:
        raise HTTPException(status_code=404, detail="Профиль бизнеса не найден")
    return business


class DeadlineCreatePayload(BaseModel):
    title: str = Field(min_length=3, max_length=500)
    description: str | None = Field(default=None, max_length=5000)
    deadline_type: Literal["user_task", "tax", "reporting", "legal", "other"] = "user_task"
    due_at: datetime
    source_url: str | None = Field(default=None, max_length=2000)
    source_label: str | None = Field(default=None, max_length=300)


class SignalStatusPayload(BaseModel):
    status: Literal["new", "in_progress", "completed", "not_relevant"]
    reason: str | None = Field(default=None, min_length=5, max_length=2000)


@router.get("/businesses/{business_id}/signals")
def list_business_signals(
    business_id: UUID,
    status: str | None = None,
    limit: int = 100,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    business = _owned_business(db, business_id, user)
    rows = materialize_business_signals(db, business)
    if status:
        rows = [row for row in rows if row.status == status]
    return [serialize_signal(row) for row in rows[:max(1, min(limit, 200))]]


@router.get("/businesses/{business_id}/today")
def get_today_overview(
    business_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    business = _owned_business(db, business_id, user)
    rows = materialize_business_signals(db, business)
    now = datetime.now(timezone.utc)
    actionable = [row for row in rows if row.status in {"new", "in_progress"}]
    actionable.sort(key=lambda row: (-row.significance, row.due_at or datetime.max.replace(tzinfo=timezone.utc)))
    upcoming = [row for row in rows if row.due_at and now <= row.due_at <= now + timedelta(days=30) and row.status not in {"completed", "not_relevant"}]
    profile = db.query(ProcurementProfile).filter(ProcurementProfile.business_id == business.id).first()
    data_status = []
    if profile and profile.participation_status in {"planning", "participating"}:
        source = db.query(ProcurementSource).filter(ProcurementSource.slug == "eis-machine-readable").first()
        if not source or not source.is_enabled or source.access_status != "connected":
            data_status.append({"kind": "procurement", "label": "ЕИС не подключена — данные о закупках пока недоступны."})
    week_ago = now - timedelta(days=7)
    recent = [row for row in rows if row.created_at and row.created_at >= week_ago]
    return {
        "top_actions": [serialize_signal(row) for row in actionable[:5]],
        "upcoming_deadlines": [serialize_signal(row) for row in upcoming[:10]],
        "new_this_week": len(recent),
        "data_status": data_status,
        "as_of": now,
    }


@router.post("/businesses/{business_id}/deadlines", status_code=201)
def create_business_deadline(
    business_id: UUID,
    payload: DeadlineCreatePayload,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    business = _owned_business(db, business_id, user)
    due_at = payload.due_at
    if due_at.tzinfo is None:
        due_at = due_at.replace(tzinfo=timezone.utc)
    deadline = BusinessDeadline(
        business_id=business.id,
        created_by_user_id=user.id,
        title=payload.title.strip(),
        description=payload.description,
        deadline_type=payload.deadline_type,
        due_at=due_at,
        source_url=payload.source_url,
        source_label=payload.source_label or "Задача бизнеса",
        is_verified=bool(payload.source_url),
    )
    db.add(deadline)
    db.flush()
    record_admin_audit(db, user.id, "business_deadline.created", "business_deadline", str(deadline.id), payload.model_dump(mode="json"))
    db.commit()
    db.refresh(deadline)
    return {"id": str(deadline.id), "title": deadline.title, "due_at": deadline.due_at}


@router.patch("/signals/{signal_id}/status")
def update_signal_status(
    signal_id: UUID,
    payload: SignalStatusPayload,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    signal = db.query(Signal).join(
        Business, Business.id == Signal.business_id
    ).filter(
        Signal.id == signal_id,
        Business.owner_user_id == user.id,
    ).first()
    if signal is None:
        raise HTTPException(status_code=404, detail="Сигнал не найден")
    if payload.status == "not_relevant" and not payload.reason:
        raise HTTPException(status_code=422, detail="Укажите причину, почему сигнал не относится к бизнесу")
    before = {"status": signal.status, "not_relevant_reason": signal.not_relevant_reason}
    signal.status = payload.status
    signal.not_relevant_reason = payload.reason.strip() if payload.status == "not_relevant" and payload.reason else None
    signal.completed_at = datetime.now(timezone.utc) if payload.status == "completed" else None
    record_admin_audit(db, user.id, "signal.status_changed", "signal", str(signal.id), {"before": before, "after": {"status": signal.status, "not_relevant_reason": signal.not_relevant_reason}})
    db.commit()
    db.refresh(signal)
    return serialize_signal(signal)
