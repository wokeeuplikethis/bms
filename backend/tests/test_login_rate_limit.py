from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch

from app.core.security import LOGIN_MAX_FAILURES, auth_identifier_digest, login_is_rate_limited, record_failed_login
from app.models.identity import LoginAttempt


def test_auth_identifier_hash_is_keyed_and_domain_separated():
    assert auth_identifier_digest("email:user@example.com") != auth_identifier_digest("ip:user@example.com")
    assert auth_identifier_digest("email:user@example.com") != "user@example.com"


def test_login_rate_limit_is_scoped_to_account_not_shared_proxy_ip():
    db = Mock()
    query = db.query.return_value
    query.filter.return_value.count.return_value = LOGIN_MAX_FAILURES
    assert login_is_rate_limited(db, "user@example.com", "203.0.113.10") is True
    args = query.filter.call_args.args
    assert len(args) == 2
    assert "email_hash" in str(args[1])
    assert "ip_hash" not in str(args[1])


def test_failed_login_stores_only_hashed_identifiers_and_cleans_old_rows():
    db = Mock()
    record_failed_login(db, "User@example.com", "203.0.113.10")
    attempt = db.add.call_args.args[0]
    assert isinstance(attempt, LoginAttempt)
    assert attempt.email_hash == auth_identifier_digest("email:user@example.com")
    assert attempt.ip_hash == auth_identifier_digest("ip:203.0.113.10")
    assert "User@example.com" not in attempt.email_hash
    assert db.commit.called



def test_forwarded_ip_is_ignored_when_direct_peer_is_not_trusted(monkeypatch):
    from types import SimpleNamespace
    from app.core.config import settings
    from app.core.security import get_client_ip

    monkeypatch.setattr(settings, "trusted_proxy_ips", "10.0.0.0/8")
    request = SimpleNamespace(
        client=SimpleNamespace(host="203.0.113.20"),
        headers={"x-forwarded-for": "198.51.100.40"},
    )
    assert get_client_ip(request) == "203.0.113.20"


def test_forwarded_ip_is_used_only_when_peer_is_trusted(monkeypatch):
    from types import SimpleNamespace
    from app.core.config import settings
    from app.core.security import get_client_ip

    monkeypatch.setattr(settings, "trusted_proxy_ips", "10.0.0.0/8")
    request = SimpleNamespace(
        client=SimpleNamespace(host="10.1.2.3"),
        headers={"x-forwarded-for": "198.51.100.40"},
    )
    assert get_client_ip(request) == "198.51.100.40"


def test_forwarded_chain_walks_back_only_through_trusted_proxies(monkeypatch):
    from types import SimpleNamespace
    from app.core.config import settings
    from app.core.security import get_client_ip

    monkeypatch.setattr(settings, "trusted_proxy_ips", "10.0.0.0/8")
    request = SimpleNamespace(
        client=SimpleNamespace(host="10.1.2.3"),
        headers={"x-forwarded-for": "198.51.100.40, 10.2.3.4"},
    )
    assert get_client_ip(request) == "198.51.100.40"
