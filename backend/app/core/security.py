import hashlib
import hmac
import ipaddress
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import Request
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


def get_client_ip(request: Request) -> str:
    """Resolve the client address without trusting arbitrary forwarded headers."""
    peer = request.client.host if request.client else "unknown"
    try:
        current = ipaddress.ip_address(peer)
    except ValueError:
        return peer

    configured = []
    for value in settings.trusted_proxy_ips.split(","):
        value = value.strip()
        if not value:
            continue
        try:
            configured.append(ipaddress.ip_network(value, strict=False))
        except ValueError:
            continue

    def trusted(address) -> bool:
        return any(address in network for network in configured)

    if not trusted(current):
        return str(current)

    forwarded = request.headers.get("x-forwarded-for", "")
    if not forwarded:
        return str(current)
    try:
        hops = [ipaddress.ip_address(value.strip()) for value in forwarded.split(",") if value.strip()]
    except ValueError:
        return str(current)

    # Walk from the directly connected proxy towards the client. A forwarded
    # address is trusted only while the hop to its right is a configured proxy.
    for candidate in reversed(hops):
        if not trusted(current):
            break
        current = candidate
        if not trusted(current):
            return str(current)
    return str(current)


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
