import logging
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.business import Business
from app.models.identity import User
from app.models.notifications import NotificationEvent, NotificationPreference

logger = logging.getLogger(__name__)


def generate_scheduled_notifications(db: Session) -> None:
    """Materialize urgent in-app alerts and a weekly digest without external delivery."""
    from app.api.routes.risks import get_business_risks

    now = datetime.now(timezone.utc)
    weekly_window = now.weekday() == 0 and now.hour == 7
    businesses = db.query(Business).all()
    for business in businesses:
        owner = db.query(User).filter(User.id == business.owner_user_id, User.is_active.is_(True)).first()
        if owner is None:
            continue
        preferences = db.get(NotificationPreference, owner.id)
        urgent_enabled = preferences.urgent_risks_enabled if preferences else True
        digest_enabled = preferences.weekly_digest_enabled if preferences else True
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
                dedupe_key = "risk:" + str(business.id) + ":" + str(risk.get("id", ""))
                exists = db.query(NotificationEvent.id).filter(
                    NotificationEvent.dedupe_key == dedupe_key
                ).first()
                if exists:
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

        if digest_enabled and weekly_window:
            year, week, _ = now.isocalendar()
            dedupe_key = "weekly:" + str(business.id) + ":" + str(year) + "-W" + str(week)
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
                    payload={"week": str(year) + "-W" + str(week)},
                    dedupe_key=dedupe_key,
                )
                db.add(event)
                try:
                    db.commit()
                except IntegrityError:
                    db.rollback()
