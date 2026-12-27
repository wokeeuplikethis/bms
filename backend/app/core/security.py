import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.identity import LoginAttempt, User, UserSession

_password_hasher = PasswordHasher()

LOGIN_WINDOW_MINUTES = 15
LOGIN_MAX_FAILURES = 5


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def auth_identifier_digest(value: str) -> str:
    return hmac.new(settings.secret_key.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()


def login_is_rate_limited(db: Session, email: str, ip_address: str) -> bool:
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=LOGIN_WINDOW_MINUTES)
    email_hash = auth_identifier_digest("email:" + email.lower())
    attempts = db.query(LoginAttempt).filter(
        LoginAttempt.attempted_at >= cutoff,
        LoginAttempt.email_hash == email_hash,
    ).count()
    return attempts >= LOGIN_MAX_FAILURES


def record_failed_login(db: Session, email: str, ip_address: str) -> None:
    email_hash = auth_identifier_digest("email:" + email.lower())
    ip_hash = auth_identifier_digest("ip:" + ip_address)
    db.add(LoginAttempt(email_hash=email_hash, ip_hash=ip_hash))
    cutoff = datetime.now(timezone.utc) - timedelta(days=1)
    db.query(LoginAttempt).filter(LoginAttempt.attempted_at < cutoff).delete(synchronize_session=False)
    db.commit()


def csrf_token_for_session(session_token: str) -> str:
    """Return a stable, secret-bound CSRF token for one authenticated session."""
    return hmac.new(
        settings.secret_key.encode("utf-8"),
        ("bms-csrf:" + session_token).encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def create_session(db: Session, user: User) -> tuple[str, str]:
    token = secrets.token_urlsafe(48)
    csrf_token = csrf_token_for_session(token)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.session_ttl_hours)
    db.add(UserSession(user_id=user.id, token_hash=digest(token), csrf_hash=digest(csrf_token), expires_at=expires_at))
    db.commit()
    return token, csrf_token
