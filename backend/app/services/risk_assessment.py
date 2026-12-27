from datetime import datetime, timedelta, timezone


def classify_notice_deadline(deadline: datetime, now: datetime | None = None) -> str | None:
    current = now or datetime.now(timezone.utc)
    if deadline.tzinfo is None:
        deadline = deadline.replace(tzinfo=timezone.utc)
    hours_left = (deadline - current).total_seconds() / 3600
    if hours_left < 0:
        return None
    if hours_left <= 24:
        return "critical"
    if hours_left <= 72:
        return "high"
    if hours_left <= 168:
        return "medium"
    return None


def source_freshness(last_success_at: datetime | None, now: datetime | None = None) -> str:
    if last_success_at is None:
        return "never"
    current = now or datetime.now(timezone.utc)
    if last_success_at.tzinfo is None:
        last_success_at = last_success_at.replace(tzinfo=timezone.utc)
    age = current - last_success_at
    if age > timedelta(hours=72):
        return "stale"
    if age > timedelta(hours=24):
        return "aging"
    return "fresh"
