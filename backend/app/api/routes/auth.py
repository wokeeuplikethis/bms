import secrets
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session
from app.api.deps import get_current_session, get_current_user, require_csrf
from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    LOGIN_WINDOW_MINUTES, create_session, digest, hash_password, login_is_rate_limited,
    record_failed_login, verify_password,
)
from app.models.identity import User, UserSession
from app.schemas.auth import AuthResponse, LoginRequest, SetupRequest, UserResponse

router = APIRouter(prefix="/auth", tags=["authentication"])


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key="bms_session", value=token, httponly=True, secure=settings.cookie_secure,
        samesite="lax", max_age=settings.session_ttl_hours * 3600, path="/",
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
    return AuthResponse(user=UserResponse(id=str(user.id), email=user.email, role=user.role), csrf_token=csrf)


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
    return AuthResponse(user=UserResponse(id=str(user.id), email=user.email, role=user.role), csrf_token=csrf)


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)):
    return UserResponse(id=str(user.id), email=user.email, role=user.role)


@router.get("/session", response_model=AuthResponse)
def restore_session(context: tuple[User, UserSession] = Depends(get_current_session), db: Session = Depends(get_db)):
    csrf = secrets.token_urlsafe(32)
    context[1].csrf_hash = digest(csrf)
    db.commit()
    user = context[0]
    return AuthResponse(user=UserResponse(id=str(user.id), email=user.email, role=user.role), csrf_token=csrf)


@router.post("/logout", status_code=204)
def logout(response: Response, context: tuple[User, UserSession] = Depends(get_current_session), user: User = Depends(require_csrf), db: Session = Depends(get_db)):
    db.delete(context[1])
    db.commit()
    response.delete_cookie("bms_session", path="/", secure=settings.cookie_secure, httponly=True, samesite="lax")
