import logging
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import text

from app.core.database import SessionLocal
from app.models.legislation import LawSource
from app.services.source_sync import sync_source
from app.services.notification_scheduler import generate_scheduled_notifications
from app.services.oktmo_import import sync_territory_catalog_from_github

logger = logging.getLogger(__name__)
_LOCK_NAME = "legislation-source-poll"
_LOCK_LEASE = timedelta(minutes=15)
scheduler = BackgroundScheduler(timezone="UTC")


def run_due_sources() -> None:
    db = SessionLocal()
    owner_token = uuid4().hex
    lock_acquired = False
    try:
        now = datetime.now(timezone.utc)
        acquired = db.execute(
            text("""
                UPDATE scheduler_locks
                SET owner_token = :owner_token, locked_until = :locked_until
                WHERE lock_name = :lock_name
                  AND (locked_until IS NULL OR locked_until < :now)
                RETURNING lock_name
            """),
            {
                "owner_token": owner_token,
                "locked_until": now + _LOCK_LEASE,
                "lock_name": _LOCK_NAME,
                "now": now,
            },
        ).scalar()
        db.commit()
        lock_acquired = bool(acquired)
        if not lock_acquired:
            logger.warning("Legislation polling skipped: another replica holds the scheduler lease")
            return

        logger.info("Legislation source polling started")
        sources = db.query(LawSource).filter(
            LawSource.is_enabled.is_(True),
            LawSource.access_mode.in_(["rss", "html", "pravo_consolidated"]),
        ).all()
        for source in sources:
            now = datetime.now(timezone.utc)
            due = source.last_checked_at is None or (
                now - source.last_checked_at >= timedelta(minutes=source.polling_interval_minutes)
            )
            if due:
                result = sync_source(db, source)
                logger.info("Legislation source polling result: %s", result)
        generate_scheduled_notifications(db)
        logger.info("Legislation source polling finished")
    except Exception:
        db.rollback()
        logger.exception("Legislation source polling failed")
    finally:
        if lock_acquired:
            try:
                db.execute(
                    text("""
                        UPDATE scheduler_locks
                        SET owner_token = NULL, locked_until = NULL
                        WHERE lock_name = :lock_name AND owner_token = :owner_token
                    """),
                    {"lock_name": _LOCK_NAME, "owner_token": owner_token},
                )
                db.commit()
            except Exception:
                db.rollback()
                logger.exception("Failed to release legislation scheduler lease")
        db.close()



def run_territory_catalog_sync() -> None:
    db = SessionLocal()
    try:
        result = sync_territory_catalog_from_github(db)
        logger.info("Official territorial catalog check completed: %s", result)
    except Exception:
        db.rollback()
        logger.exception("Official territorial catalog check failed; the previous catalog remains active")
    finally:
        db.close()

def start_source_scheduler() -> None:
    if scheduler.running:
        return
    now = datetime.now(timezone.utc)
    scheduler.add_job(
        run_due_sources,
        "interval",
        minutes=10,
        id="legislation-source-poll",
        replace_existing=True,
        next_run_time=now + timedelta(seconds=5),
        max_instances=1,
        coalesce=True,
    )
    # GitHub Actions validates and refreshes the Rosstat snapshot at 04:23 UTC.
    # Pull the signed-by-hash normalized snapshot afterwards, without requiring a
    # Railway redeployment, and also reconcile once shortly after app startup.
    scheduler.add_job(
        run_territory_catalog_sync,
        "date",
        run_date=now + timedelta(seconds=15),
        id="territory-catalog-bootstrap",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.add_job(
        run_territory_catalog_sync,
        "cron",
        hour=5,
        minute=0,
        id="territory-catalog-daily",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    logger.info("Legislation and territorial catalog schedulers started")


def stop_source_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=True)
