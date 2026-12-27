from datetime import datetime, timedelta, timezone

from app.services.risk_assessment import classify_notice_deadline, source_freshness


def test_deadline_severity_buckets():
    now = datetime(2026, 12, 27, tzinfo=timezone.utc)
    assert classify_notice_deadline(now + timedelta(hours=12), now) == "critical"
    assert classify_notice_deadline(now + timedelta(hours=48), now) == "high"
    assert classify_notice_deadline(now + timedelta(days=5), now) == "medium"
    assert classify_notice_deadline(now + timedelta(days=9), now) is None
    assert classify_notice_deadline(now - timedelta(seconds=1), now) is None


def test_source_freshness_buckets():
    now = datetime(2026, 12, 27, tzinfo=timezone.utc)
    assert source_freshness(None, now) == "never"
    assert source_freshness(now - timedelta(hours=12), now) == "fresh"
    assert source_freshness(now - timedelta(hours=48), now) == "aging"
    assert source_freshness(now - timedelta(days=4), now) == "stale"
