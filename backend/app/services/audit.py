from uuid import UUID

from sqlalchemy.orm import Session

from app.models.audit import AdminAuditEvent


def record_admin_audit(
    db: Session,
    actor_user_id: UUID | None,
    action: str,
    entity_type: str,
    entity_id: str | None,
    details: dict | None = None,
) -> None:
    db.add(AdminAuditEvent(
        actor_user_id=actor_user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details or {},
    ))
