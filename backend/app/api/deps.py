import secrets
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import digest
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


def get_current_user(context: tuple[User, UserSession] = Depends(get_current_session)) -> User:
    return context[0]


def require_csrf(request: Request, context: tuple[User, UserSession] = Depends(get_current_session)) -> User:
    csrf = request.headers.get("X-CSRF-Token", "")
    supplied_hash = digest(csrf) if csrf else ""
    if not csrf or not secrets.compare_digest(supplied_hash, context[1].csrf_hash):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF validation failed")
    return context[0]
