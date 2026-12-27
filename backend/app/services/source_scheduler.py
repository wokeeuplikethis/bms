import logging
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import func, text

from app.core.database import SessionLocal
from app.models.legislation import LawSource
from app.models.territory import Territory
from app.services.source_sync import sync_source
from app.services.oktmo_import import sync_territory_catalog
from app.services.notification_scheduler import generate_scheduled_notifications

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


def run_territory_catalog_sync(*, only_if_empty: bool = False) -> None:
    db = SessionLocal()
    try:
        active_regions = db.query(func.count(Territory.code)).filter(
            Territory.level == "region",
            Territory.is_active.is_(True),
        ).scalar() or 0
        if only_if_empty and active_regions:
            return
        result = sync_territory_catalog(db)
        logger.info("Official OKTMO catalog updated: %s", result)
    except Exception:
        db.rollback()
        logger.exception("Official OKTMO catalog update failed; previous catalog is preserved")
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
    # Bootstrap the territorial reference data on an empty Development/Production
    # database, then refresh it daily from the current Rosstat open-data resource.
    scheduler.add_job(
        run_territory_catalog_sync,
        "date",
        run_date=now + timedelta(seconds=12),
        kwargs={"only_if_empty": True},
        id="territory-catalog-bootstrap",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.add_job(
        run_territory_catalog_sync,
        "cron",
        hour=3,
        minute=20,
        id="territory-catalog-daily",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    scheduler.start()
    logger.info("Legislation and reference-data schedulers started")


def stop_source_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=True)
