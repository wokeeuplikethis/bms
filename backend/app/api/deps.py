import secrets
from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import csrf_token_for_session, digest
from app.models.identity import User, UserSession


def get_current_session(request: Request, db: Session = Depends(get_db)) -> tuple[User, UserSession]:
    raw_token = request.cookies.get("bms_session")
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    session = db.query(UserSession).filter(UserSession.token_hash == digest(raw_token)).first()
    if not session or session.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired")
    user = db.get(User, session.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User is inactive")
    return user, session


def effective_user(context: tuple[User, UserSession], db: Session):
    admin, session = context
    if not session.impersonated_user_id:
        return admin
    target = db.get(User, session.impersonated_user_id)
    if not target or not target.is_active or admin.role != "admin":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Тестовая сессия недействительна")
    # Never mutate the persisted User row: an administrator is always a regular user in test mode.
    return SimpleNamespace(
        id=target.id,
        email=target.email,
        role="user",
        is_active=target.is_active,
        is_impersonating=True,
        admin_email=admin.email,
        impersonated_business_id=str(session.impersonated_business_id) if session.impersonated_business_id else None,
    )


def get_current_user(context: tuple[User, UserSession] = Depends(get_current_session), db: Session = Depends(get_db)):
    return effective_user(context, db)


def require_csrf(request: Request, context: tuple[User, UserSession] = Depends(get_current_session), db: Session = Depends(get_db)):
    csrf = request.headers.get("X-CSRF-Token", "")
    raw_token = request.cookies.get("bms_session", "")
    supplied_hash = digest(csrf) if csrf else ""
    stored_match = bool(csrf) and secrets.compare_digest(supplied_hash, context[1].csrf_hash)
    stable_token = csrf_token_for_session(raw_token) if raw_token else ""
    stable_match = bool(csrf and stable_token) and secrets.compare_digest(csrf, stable_token)
    # Keep accepting the pre-deployment token for existing sessions while all tabs
    # can immediately use the same deterministic token returned by /auth/session.
    if not (stored_match or stable_match):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF validation failed")
    return effective_user(context, db)
