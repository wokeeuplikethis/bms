from app.core.config import Settings
from app.core.security import csrf_token_for_session, hash_password, verify_password


def test_password_hash_is_not_plaintext():
    password = "correct-horse-battery-staple"
    encoded = hash_password(password)
    assert encoded != password
    assert verify_password(encoded, password)


def test_wrong_password_is_rejected():
    encoded = hash_password("correct-horse-battery-staple")
    assert not verify_password(encoded, "incorrect-password")


def test_csrf_token_is_stable_per_session_and_unique_between_sessions():
    first = csrf_token_for_session("session-token-one")
    assert first == csrf_token_for_session("session-token-one")
    assert first != csrf_token_for_session("session-token-two")
    assert len(first) == 64


def test_neon_postgresql_url_uses_psycopg3():
    settings = Settings(_env_file=None, database_url="postgresql://user:pass@host/db?sslmode=require")
    assert settings.database_url == "postgresql+psycopg://user:pass@host/db?sslmode=require"


def test_legacy_postgres_url_uses_psycopg3():
    settings = Settings(_env_file=None, database_url="postgres://user:pass@host/db")
    assert settings.database_url == "postgresql+psycopg://user:pass@host/db"
