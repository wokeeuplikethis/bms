from types import SimpleNamespace
import pytest

from app.services.source_sync import _safe_feed_url


def test_source_feed_requires_https_and_exact_allowlisted_host():
    source = SimpleNamespace(
        feed_url="http://www.nalog.gov.ru/rn77/rss/",
        allowed_host="www.nalog.gov.ru",
    )
    with pytest.raises(ValueError):
        _safe_feed_url(source)


def test_source_feed_rejects_unapproved_host():
    source = SimpleNamespace(
        feed_url="https://evil.example/rss",
        allowed_host="www.nalog.gov.ru",
    )
    with pytest.raises(ValueError):
        _safe_feed_url(source)


def test_source_feed_rejects_embedded_credentials():
    source = SimpleNamespace(
        feed_url="https://user:pass@www.nalog.gov.ru/rss",
        allowed_host="www.nalog.gov.ru",
    )
    with pytest.raises(ValueError):
        _safe_feed_url(source)
