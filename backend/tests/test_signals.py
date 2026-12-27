from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.services.signals import calculate_scores, score_urgency


def test_urgency_score_uses_due_date_bands():
    now = datetime(2026, 12, 28, tzinfo=timezone.utc)
    assert score_urgency(now - timedelta(hours=1), now) == 100
    assert score_urgency(now + timedelta(days=2), now) == 90
    assert score_urgency(now + timedelta(days=5), now) == 75
    assert score_urgency(now + timedelta(days=20), now) == 55
    assert score_urgency(now + timedelta(days=60), now) == 25
    assert score_urgency(None, now) == 25


def test_significance_and_confidence_use_visible_configurable_coefficients():
    config = SimpleNamespace(
        urgency_weight=0.6,
        impact_weight=0.4,
        profile_completeness_weight=0.5,
        match_quality_weight=0.3,
        verification_weight=0.2,
        version=3,
    )
    significance, confidence, scoring, confidence_details = calculate_scores(
        urgency=80, impact=50, profile_score=100, match_quality=60,
        verification_score=50, config=config,
    )
    assert significance == 68
    assert confidence == 78
    assert scoring["config_version"] == 3
    assert confidence_details["match_quality_weight"] == 0.3
