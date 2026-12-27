from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import text

from app.core.database import SessionLocal
from app.models.legislation import LawSource
from app.services.source_sync import sync_source

_LOCK_KEY = 731904221
scheduler = BackgroundScheduler(timezone="UTC")


def run_due_sources() -> None:
    db = SessionLocal()
    lock_acquired = False
    try:
        lock_acquired = bool(db.execute(
            text("SELECT pg_try_advisory_lock(:lock_key)"),
            {"lock_key": _LOCK_KEY},
        ).scalar())
        if not lock_acquired:
            return

        now = datetime.now(timezone.utc)
        sources = db.query(LawSource).filter(
            LawSource.is_enabled.is_(True),
            LawSource.access_mode == "rss",
        ).all()
        for source in sources:
            due = source.last_checked_at is None or (
                now - source.last_checked_at >= timedelta(minutes=source.polling_interval_minutes)
            )
            if due:
                sync_source(db, source)
    finally:
        if lock_acquired:
            try:
                db.execute(text("SELECT pg_advisory_unlock(:lock_key)"), {"lock_key": _LOCK_KEY})
                db.commit()
            except Exception:
                db.rollback()
        db.close()


def start_source_scheduler() -> None:
    if scheduler.running:
        return
    scheduler.add_job(
        run_due_sources,
        "interval",
        minutes=10,
        id="legislation-source-poll",
        replace_existing=True,
        next_run_time=datetime.now(timezone.utc) + timedelta(minutes=1),
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()


def stop_source_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=True)
