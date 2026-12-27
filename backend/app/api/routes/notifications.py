from datetime import datetime, timezone
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_csrf
from app.core.database import get_db
from app.models.identity import User
from app.models.notifications import NotificationEvent, NotificationPreference

router = APIRouter(prefix="/notifications", tags=["in-app notifications"])


class NotificationPreferencesPayload(BaseModel):
    weekly_digest_enabled: bool = True
    urgent_risks_enabled: bool = True
    timezone_name: str = "Europe/Moscow"

    @field_validator("timezone_name")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        value = value.strip()
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("Выберите часовой пояс из списка IANA.") from exc
        if len(value) > 64:
            raise ValueError("Название часового пояса слишком длинное.")
        return value


@router.get("")
def list_notifications(
    limit: int = 50,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    limit = max(1, min(limit, 100))
    events = db.query(NotificationEvent).filter(
        NotificationEvent.user_id == user.id
    ).order_by(NotificationEvent.created_at.desc()).limit(limit).all()
    preferences = db.get(NotificationPreference, user.id)
    return {
        "items": [{
            "id": str(item.id),
            "business_id": str(item.business_id) if item.business_id else None,
            "kind": item.kind,
            "severity": item.severity,
            "title": item.title,
            "body": item.body,
            "payload": item.payload or {},
            "created_at": item.created_at,
            "read_at": item.read_at,
        } for item in events],
        "unread_count": db.query(NotificationEvent).filter(
            NotificationEvent.user_id == user.id,
            NotificationEvent.read_at.is_(None),
        ).count(),
        "preferences": {
            "weekly_digest_enabled": preferences.weekly_digest_enabled if preferences else True,
            "urgent_risks_enabled": preferences.urgent_risks_enabled if preferences else True,
            "timezone_name": preferences.timezone_name if preferences else "Europe/Moscow",
        },
    }


@router.put("/preferences")
def update_notification_preferences(
    payload: NotificationPreferencesPayload,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    preferences = db.get(NotificationPreference, user.id)
    if preferences is None:
        preferences = NotificationPreference(user_id=user.id, **payload.model_dump())
        db.add(preferences)
    else:
        preferences.weekly_digest_enabled = payload.weekly_digest_enabled
        preferences.urgent_risks_enabled = payload.urgent_risks_enabled
        preferences.timezone_name = payload.timezone_name
    db.commit()
    return payload.model_dump()


@router.post("/{notification_id}/read")
def mark_notification_read(
    notification_id: UUID,
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    item = db.query(NotificationEvent).filter(
        NotificationEvent.id == notification_id,
        NotificationEvent.user_id == user.id,
    ).first()
    if item is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    if item.read_at is None:
        item.read_at = datetime.now(timezone.utc)
        db.commit()
    return {"id": str(item.id), "read_at": item.read_at}


@router.post("/read-all")
def mark_all_notifications_read(
    user: User = Depends(require_csrf),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    count = db.query(NotificationEvent).filter(
        NotificationEvent.user_id == user.id,
        NotificationEvent.read_at.is_(None),
    ).update({NotificationEvent.read_at: now}, synchronize_session=False)
    db.commit()
    return {"updated": count}
