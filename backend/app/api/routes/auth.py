import secrets
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import effective_user, get_current_session, get_current_user, require_csrf
from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    LOGIN_WINDOW_MINUTES, create_session, csrf_token_for_session, digest, hash_password, login_is_rate_limited,
    record_failed_login, verify_password,
)
from app.models.business import Business
from app.models.identity import User, UserSession
from app.schemas.auth import AuthResponse, LoginRequest, SetupRequest, UserResponse

router = APIRouter(prefix="/auth", tags=["authentication"])


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key="bms_session", value=token, httponly=True, secure=settings.cookie_secure,
        samesite="lax", max_age=settings.session_ttl_hours * 3600, path="/",
    )


def user_payload(user, session: UserSession | None = None, admin: User | None = None) -> UserResponse:
    impersonating = bool((session and session.impersonated_user_id and admin) or getattr(user, "is_impersonating", False))
    return UserResponse(
        id=str(user.id),
        email=user.email,
        role="user" if impersonating else user.role,
        is_impersonating=impersonating,
        admin_email=(admin.email if admin else getattr(user, "admin_email", None)) if impersonating else None,
        impersonated_business_id=str(session.impersonated_business_id) if impersonating and session.impersonated_business_id else None,
    )


@router.post("/setup", response_model=AuthResponse, status_code=201)
def setup(payload: SetupRequest, response: Response, db: Session = Depends(get_db)):
    if not settings.setup_token or not secrets.compare_digest(payload.setup_token, settings.setup_token):
        raise HTTPException(status_code=403, detail="Initial setup is not enabled or token is invalid")
    if db.query(User).count():
        raise HTTPException(status_code=409, detail="Initial account already exists")
    user = User(email=payload.email.lower(), password_hash=hash_password(payload.password), role="admin")
    db.add(user)
    db.commit()
    db.refresh(user)
    token, csrf = create_session(db, user)
    set_session_cookie(response, token)
    return AuthResponse(user=user_payload(user), csrf_token=csrf)


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    email = payload.email.lower()
    ip_address = request.client.host if request.client else "unknown"

    if login_is_rate_limited(db, email, ip_address):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts. Try again in 15 minutes.",
            headers={"Retry-After": str(LOGIN_WINDOW_MINUTES * 60)},
        )

    user = db.query(User).filter(User.email == email).first()
    if not user or not user.is_active or not verify_password(user.password_hash, payload.password):
        record_failed_login(db, email, ip_address)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    token, csrf = create_session(db, user)
    set_session_cookie(response, token)
    return AuthResponse(user=user_payload(user), csrf_token=csrf)


@router.get("/me", response_model=UserResponse)
def me(user=Depends(get_current_user)):
    return user_payload(user)


@router.get("/session", response_model=AuthResponse)
def restore_session(
    request: Request,
    context: tuple[User, UserSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    csrf = csrf_token_for_session(request.cookies.get("bms_session", ""))
    user = effective_user(context, db)
    return AuthResponse(
        user=user_payload(user, context[1], context[0] if context[1].impersonated_user_id else None),
        csrf_token=csrf,
    )


@router.post("/impersonation/start/{business_id}", response_model=AuthResponse)
def start_impersonation(
    business_id: UUID,
    request: Request,
    context: tuple[User, UserSession] = Depends(get_current_session),
    _csrf_user=Depends(require_csrf),
    db: Session = Depends(get_db),
):
    admin, session = context
    if admin.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    if session.impersonated_user_id:
        raise HTTPException(status_code=409, detail="Сначала завершите текущий тестовый вход")
    business = db.query(Business).filter(Business.id == business_id).first()
    if not business:
        raise HTTPException(status_code=404, detail="Профиль бизнеса не найден")
    target = db.get(User, business.owner_user_id)
    if not target or not target.is_active:
        raise HTTPException(status_code=404, detail="Владелец профиля не найден или отключён")

    csrf = csrf_token_for_session(request.cookies.get("bms_session", ""))
    session.impersonated_user_id = target.id
    session.impersonated_business_id = business.id
    session.impersonation_started_at = datetime.now(timezone.utc)
    session.csrf_hash = digest(csrf)
    db.commit()
    return AuthResponse(
        user=user_payload(target, session, admin),
        csrf_token=csrf,
    )


@router.post("/impersonation/stop", response_model=AuthResponse)
def stop_impersonation(
    request: Request,
    context: tuple[User, UserSession] = Depends(get_current_session),
    _csrf_user=Depends(require_csrf),
    db: Session = Depends(get_db),
):
    admin, session = context
    if admin.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    if not session.impersonated_user_id:
        raise HTTPException(status_code=409, detail="Тестовый вход не активен")
    session.impersonated_user_id = None
    session.impersonated_business_id = None
    session.impersonation_started_at = None
    csrf = csrf_token_for_session(request.cookies.get("bms_session", ""))
    db.commit()
    return AuthResponse(user=user_payload(admin), csrf_token=csrf)


@router.post("/logout", status_code=204)
def logout(response: Response, context: tuple[User, UserSession] = Depends(get_current_session), user=Depends(require_csrf), db: Session = Depends(get_db)):
    db.delete(context[1])
    db.commit()
    response.delete_cookie("bms_session", path="/", secure=settings.cookie_secure, httponly=True, samesite="lax")
