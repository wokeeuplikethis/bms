import logging
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.business import Business
from app.models.identity import User
from app.models.notifications import NotificationEvent, NotificationPreference

logger = logging.getLogger(__name__)


def weekly_digest_period(now: datetime, timezone_name: str) -> str | None:
    """Return the local ISO week once its Monday 07:00 delivery time has passed."""
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    try:
        user_timezone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError):
        user_timezone = timezone.utc
    local_now = now.astimezone(user_timezone)
    monday = local_now.date() - timedelta(days=local_now.weekday())
    due_at = datetime.combine(monday, time(hour=7), tzinfo=user_timezone)
    if local_now < due_at:
        return None
    iso_year, iso_week, _ = local_now.isocalendar()
    return f"{iso_year}-W{iso_week:02d}"


def risk_notification_dedupe_key(business_id, risk: dict) -> str:
    """Deduplicate one urgency episode, not every future state of the same risk."""
    effective = risk.get("effective_from")
    if hasattr(effective, "isoformat"):
        effective = effective.isoformat()
    return ":".join([
        "risk",
        str(business_id),
        str(risk.get("id") or "unknown"),
        str(effective or "undated"),
        str(risk.get("severity") or "high"),
    ])


def generate_scheduled_notifications(db: Session) -> None:
    """Materialize urgent in-app alerts and a weekly digest without external delivery."""
    from app.api.routes.risks import get_business_risks

    now = datetime.now(timezone.utc)
    businesses = db.query(Business).all()
    for business in businesses:
        owner = db.query(User).filter(User.id == business.owner_user_id, User.is_active.is_(True)).first()
        if owner is None:
            continue
        preferences = db.get(NotificationPreference, owner.id)
        urgent_enabled = preferences.urgent_risks_enabled if preferences else True
        digest_enabled = preferences.weekly_digest_enabled if preferences else True
        digest_period = weekly_digest_period(now, preferences.timezone_name if preferences else "Europe/Moscow")
        try:
            assessment = get_business_risks(business.id, owner, db)
        except Exception:
            logger.exception("Could not assess notifications for business %s", business.id)
            db.rollback()
            continue

        if urgent_enabled:
            for risk in assessment.get("items", []):
                if risk.get("severity") not in {"critical", "high"}:
                    continue
                dedupe_key = risk_notification_dedupe_key(business.id, risk)
                exists = db.query(NotificationEvent.id).filter(
                    NotificationEvent.dedupe_key == dedupe_key
                ).first()
                if exists:
                    continue
                # Preserve compatibility with alerts created before episode-aware
                # keys; only suppress a legacy event with the same urgency/date.
                legacy_key = "risk:" + str(business.id) + ":" + str(risk.get("id", ""))
                legacy = db.query(NotificationEvent).filter(
                    NotificationEvent.dedupe_key == legacy_key
                ).first()
                effective_value = risk.get("effective_from")
                if hasattr(effective_value, "isoformat"):
                    effective_value = effective_value.isoformat()
                if (
                    legacy is not None
                    and legacy.severity == str(risk.get("severity") or "high")
                    and str((legacy.payload or {}).get("effective_from") or "") == str(effective_value or "")
                ):
                    continue
                event = NotificationEvent(
                    user_id=owner.id,
                    business_id=business.id,
                    kind=str(risk.get("kind") or "risk"),
                    severity=str(risk.get("severity") or "high"),
                    title=str(risk.get("title") or "Требуется внимание")[:300],
                    body=str(risk.get("action") or risk.get("description") or "")[:4000],
                    payload={
                        "source_url": risk.get("source_url"),
                        "effective_from": str(risk.get("effective_from") or ""),
                        "verification_state": risk.get("verification_state"),
                    },
                    dedupe_key=dedupe_key,
                )
                db.add(event)
                try:
                    db.commit()
                except IntegrityError:
                    db.rollback()

        if digest_enabled and digest_period:
            dedupe_key = "weekly:" + str(business.id) + ":" + digest_period
            exists = db.query(NotificationEvent.id).filter(
                NotificationEvent.dedupe_key == dedupe_key
            ).first()
            if not exists:
                summary = assessment.get("summary", {})
                event = NotificationEvent(
                    user_id=owner.id,
                    business_id=business.id,
                    kind="weekly_digest",
                    severity="info",
                    title="Готов недельный дайджест BMS",
                    body=(
                        "За неделю собрано сигналов: " + str(summary.get("total", 0))
                        + "; срочных: " + str(summary.get("urgent", 0))
                        + "; сроков закупок: " + str(summary.get("procurement_deadlines", 0))
                        + ". Откройте раздел «Дайджест» для подробностей и экспорта."
                    ),
                    payload={"week": digest_period, "timezone": preferences.timezone_name if preferences else "Europe/Moscow"},
                    dedupe_key=dedupe_key,
                )
                db.add(event)
                try:
                    db.commit()
                except IntegrityError:
                    db.rollback()
