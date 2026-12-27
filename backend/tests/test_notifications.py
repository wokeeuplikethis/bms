from datetime import datetime, timezone

from app.services.notification_scheduler import (
    risk_notification_dedupe_key,
    weekly_digest_period,
)


def test_weekly_digest_waits_until_monday_seven_in_user_timezone():
    before_moscow_seven = datetime(2026, 12, 28, 3, 59, tzinfo=timezone.utc)
    at_moscow_seven = datetime(2026, 12, 28, 4, 0, tzinfo=timezone.utc)

    assert weekly_digest_period(before_moscow_seven, "Europe/Moscow") is None
    assert weekly_digest_period(at_moscow_seven, "Europe/Moscow") == "2026-W53"


def test_missed_weekly_digest_is_created_after_scheduler_restart():
    # Wednesday in Moscow: Monday's scheduled run was missed, but the
    # current ISO week still has a stable id and can be generated once.
    restarted_wednesday = datetime(2026, 12, 30, 9, 0, tzinfo=timezone.utc)
    assert weekly_digest_period(restarted_wednesday, "Europe/Moscow") == "2026-W53"


def test_weekly_digest_uses_the_users_timezone_not_utc():
    # 04:00 UTC is 07:00 in Moscow, but only 05:00 in Helsinki in winter.
    at_moscow_seven = datetime(2026, 12, 28, 4, 0, tzinfo=timezone.utc)
    assert weekly_digest_period(at_moscow_seven, "Europe/Moscow") == "2026-W53"
    assert weekly_digest_period(at_moscow_seven, "Europe/Helsinki") is None


def test_invalid_timezone_falls_back_to_utc_for_scheduler_safety():
    after_utc_seven = datetime(2026, 12, 28, 7, 0, tzinfo=timezone.utc)
    assert weekly_digest_period(after_utc_seven, "Not/A_Timezone") == "2026-W53"


def test_risk_notification_deduplication_tracks_urgency_episode():
    business_id = "business-1"
    high = {
        "id": "deadline-notice-1",
        "severity": "high",
        "effective_from": "2026-12-30T12:00:00+00:00",
    }
    critical = {**high, "severity": "critical"}
    later_deadline = {**high, "effective_from": "2026-12-31T12:00:00+00:00"}

    assert risk_notification_dedupe_key(business_id, high) == risk_notification_dedupe_key(business_id, high)
    assert risk_notification_dedupe_key(business_id, high) != risk_notification_dedupe_key(business_id, critical)
    assert risk_notification_dedupe_key(business_id, high) != risk_notification_dedupe_key(business_id, later_deadline)


def test_notification_preferences_accept_only_valid_iana_timezones():
    import pytest
    from pydantic import ValidationError
    from app.api.routes.notifications import NotificationPreferencesPayload

    preferences = NotificationPreferencesPayload(timezone_name="Europe/Helsinki")
    assert preferences.timezone_name == "Europe/Helsinki"

    with pytest.raises(ValidationError):
        NotificationPreferencesPayload(timezone_name="Mars/Olympus")
