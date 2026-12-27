import logging
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import text

from app.core.database import SessionLocal, engine
from app.models.legislation import LawSource
from app.services.source_sync import sync_source

logger = logging.getLogger(__name__)
_LOCK_KEY = 731904222
scheduler = BackgroundScheduler(timezone="UTC")


def run_due_sources() -> None:
    lock_connection = engine.connect()
    lock_acquired = False
    db = SessionLocal()
    try:
        lock_acquired = bool(lock_connection.execute(
            text("SELECT pg_try_advisory_lock(:lock_key)"),
            {"lock_key": _LOCK_KEY},
        ).scalar())
        lock_connection.commit()
        if not lock_acquired:
            logger.warning("Legislation polling skipped: another replica holds the scheduler lock")
            return
        logger.info("Legislation source polling started")

        now = datetime.now(timezone.utc)
        sources = db.query(LawSource).filter(
            LawSource.is_enabled.is_(True),
            LawSource.access_mode.in_(["rss", "html"]),
        ).all()
        for source in sources:
            due = source.last_checked_at is None or (
                now - source.last_checked_at >= timedelta(minutes=source.polling_interval_minutes)
            )
            if due:
                result = sync_source(db, source)
                logger.info("Legislation source polling result: %s", result)
        logger.info("Legislation source polling finished")
    finally:
        if lock_acquired:
            try:
                lock_connection.execute(text("SELECT pg_advisory_unlock(:lock_key)"), {"lock_key": _LOCK_KEY})
                lock_connection.commit()
            except Exception:
                lock_connection.rollback()
        db.close()
        lock_connection.close()


def start_source_scheduler() -> None:
    if scheduler.running:
        return
    scheduler.add_job(
        run_due_sources,
        "interval",
        minutes=10,
        id="legislation-source-poll",
        replace_existing=True,
        next_run_time=datetime.now(timezone.utc) + timedelta(seconds=5),
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    logger.info("Legislation polling scheduler started; due sources are checked every 10 minutes")


def stop_source_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=True)
