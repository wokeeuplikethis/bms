import secrets
from datetime import datetime, timezone, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import effective_user, get_current_session, get_current_user, require_csrf
from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    LOGIN_WINDOW_MINUTES, create_session, csrf_token_for_session, digest, get_client_ip, hash_password, login_is_rate_limited,
    record_failed_login, verify_password,
)
from app.models.business import Business
from app.models.identity import User, UserSession
from app.models.user_tokens import UserInvitation, PasswordResetToken
from app.services.audit import record_admin_audit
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
    ip_address = get_client_ip(request)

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



class InvitationCreateRequest(BaseModel):
    email: str = Field(min_length=5, max_length=320, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class InvitationAcceptRequest(BaseModel):
    token: str = Field(min_length=30, max_length=128)
    password: str = Field(min_length=12, max_length=128)


class PasswordResetCompleteRequest(BaseModel):
    token: str = Field(min_length=30, max_length=128)
    password: str = Field(min_length=12, max_length=128)


class UserActiveRequest(BaseModel):
    is_active: bool


def _require_admin(user) -> None:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")


@router.get("/users")
def list_users(user=Depends(get_current_user), db: Session = Depends(get_db)):
    _require_admin(user)
    rows = db.query(User).order_by(User.created_at.desc()).all()
    return [{"id": str(row.id), "email": row.email, "role": row.role, "is_active": row.is_active, "created_at": row.created_at} for row in rows]


@router.post("/invitations", status_code=201)
def create_invitation(
    payload: InvitationCreateRequest,
    user=Depends(require_csrf),
    db: Session = Depends(get_db),
):
    _require_admin(user)
    email = payload.email.strip().lower()
    if db.query(User.id).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Пользователь с таким email уже существует")
    now = datetime.now(timezone.utc)
    previous = db.query(UserInvitation).filter(
        UserInvitation.email == email,
        UserInvitation.used_at.is_(None),
        UserInvitation.expires_at > now,
    ).all()
    for item in previous:
        item.used_at = now
    token = secrets.token_urlsafe(36)
    invitation = UserInvitation(
        email=email,
        token_hash=digest(token),
        role="user",
        expires_at=now.replace(microsecond=0) + timedelta(days=7),
        created_by_user_id=user.id,
    )
    db.add(invitation)
    db.flush()
    record_admin_audit(db, user.id, "user_invitation.created", "user_invitation", str(invitation.id), {"email": email, "expires_at": invitation.expires_at.isoformat()})
    db.commit()
    return {"id": str(invitation.id), "email": email, "invite_path": "/invite/" + token, "expires_at": invitation.expires_at}


@router.get("/invitations/{token}")
def inspect_invitation(token: str, db: Session = Depends(get_db)):
    invitation = db.query(UserInvitation).filter(UserInvitation.token_hash == digest(token)).first()
    if not invitation or invitation.used_at or invitation.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=404, detail="Приглашение недействительно или срок его действия истёк")
    return {"email": invitation.email, "expires_at": invitation.expires_at}


@router.post("/invitations/accept", response_model=AuthResponse, status_code=201)
def accept_invitation(payload: InvitationAcceptRequest, response: Response, db: Session = Depends(get_db)):
    invitation = db.query(UserInvitation).filter(
        UserInvitation.token_hash == digest(payload.token)
    ).with_for_update().first()
    now = datetime.now(timezone.utc)
    if not invitation or invitation.used_at or invitation.expires_at <= now:
        raise HTTPException(status_code=400, detail="Приглашение недействительно или срок его действия истёк")
    if db.query(User.id).filter(User.email == invitation.email).first():
        raise HTTPException(status_code=409, detail="Аккаунт с этим email уже создан")
    user = User(email=invitation.email, password_hash=hash_password(payload.password), role="user", is_active=True)
    db.add(user)
    invitation.used_at = now
    db.commit()
    db.refresh(user)
    session_token, csrf = create_session(db, user)
    set_session_cookie(response, session_token)
    return AuthResponse(user=user_payload(user), csrf_token=csrf)


@router.post("/users/{user_id}/password-reset", status_code=201)
def issue_password_reset(
    user_id: UUID,
    user=Depends(require_csrf),
    db: Session = Depends(get_db),
):
    _require_admin(user)
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    if not target.is_active:
        raise HTTPException(status_code=409, detail="Сначала разблокируйте пользователя")
    now = datetime.now(timezone.utc)
    for old in db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == target.id,
        PasswordResetToken.used_at.is_(None),
        PasswordResetToken.expires_at > now,
    ).all():
        old.used_at = now
    token = secrets.token_urlsafe(36)
    reset = PasswordResetToken(
        user_id=target.id,
        token_hash=digest(token),
        expires_at=now + timedelta(hours=1),
        created_by_user_id=user.id,
    )
    db.add(reset)
    db.flush()
    record_admin_audit(db, user.id, "password_reset.issued", "user", str(target.id), {"email": target.email, "expires_at": reset.expires_at.isoformat()})
    db.commit()
    return {"user_id": str(target.id), "email": target.email, "reset_path": "/reset-password/" + token, "expires_at": reset.expires_at}


@router.get("/password-reset/{token}")
def inspect_password_reset(token: str, db: Session = Depends(get_db)):
    reset = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == digest(token)).first()
    if not reset or reset.used_at or reset.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=404, detail="Ссылка восстановления недействительна или срок её действия истёк")
    target = db.get(User, reset.user_id)
    if not target or not target.is_active:
        raise HTTPException(status_code=404, detail="Пользователь не найден или отключён")
    return {"email": target.email, "expires_at": reset.expires_at}


@router.post("/password-reset/complete", response_model=AuthResponse)
def complete_password_reset(payload: PasswordResetCompleteRequest, response: Response, db: Session = Depends(get_db)):
    reset = db.query(PasswordResetToken).filter(
        PasswordResetToken.token_hash == digest(payload.token)
    ).with_for_update().first()
    now = datetime.now(timezone.utc)
    if not reset or reset.used_at or reset.expires_at <= now:
        raise HTTPException(status_code=400, detail="Ссылка восстановления недействительна или срок её действия истёк")
    target = db.get(User, reset.user_id)
    if not target or not target.is_active:
        raise HTTPException(status_code=404, detail="Пользователь не найден или отключён")
    target.password_hash = hash_password(payload.password)
    db.query(PasswordResetToken).filter(PasswordResetToken.user_id == target.id, PasswordResetToken.used_at.is_(None)).update({PasswordResetToken.used_at: now}, synchronize_session=False)
    db.query(UserSession).filter((UserSession.user_id == target.id) | (UserSession.impersonated_user_id == target.id)).delete(synchronize_session=False)
    db.commit()
    session_token, csrf = create_session(db, target)
    set_session_cookie(response, session_token)
    return AuthResponse(user=user_payload(target), csrf_token=csrf)


@router.patch("/users/{user_id}/active")
def set_user_active(
    user_id: UUID,
    payload: UserActiveRequest,
    user=Depends(require_csrf),
    db: Session = Depends(get_db),
):
    _require_admin(user)
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    if target.id == user.id and not payload.is_active:
        raise HTTPException(status_code=409, detail="Нельзя отключить собственную активную учётную запись")
    if target.role == "admin" and not payload.is_active:
        active_admins = db.query(User).filter(User.role == "admin", User.is_active.is_(True)).count()
        if active_admins <= 1:
            raise HTTPException(status_code=409, detail="Нельзя отключить последнюю активную учётную запись администратора")
    before = target.is_active
    target.is_active = payload.is_active
    if not payload.is_active:
        db.query(UserSession).filter(
            (UserSession.user_id == target.id) | (UserSession.impersonated_user_id == target.id)
        ).delete(synchronize_session=False)
    record_admin_audit(db, user.id, "user.active_changed", "user", str(target.id), {"before": before, "after": target.is_active})
    db.commit()
    return {"id": str(target.id), "email": target.email, "is_active": target.is_active}
