"""Independent durable worker for database-backed expiry and auth cleanup tasks."""

from __future__ import annotations

import json
import logging
import os
import secrets
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from typing import Iterator, Optional
from zoneinfo import ZoneInfo

from redis import Redis
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db import SessionLocal, engine
from app.models.entities import (
    BackgroundTaskFailure,
    Booking,
    BookingStatusHistory,
    MessageDeliveryLog,
    OTPVerification,
    RefreshToken,
    UserSession,
)
from app.services.ledger_service import transition_booking
from app.services.notifications import notify_user

IST = ZoneInfo("Asia/Kolkata")

logger = logging.getLogger("dreams.worker")
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))


def worker_health() -> None:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    Redis.from_url(settings.REDIS_URL, socket_connect_timeout=2).ping()


@contextmanager
def _session_scope(session: Optional[Session] = None) -> Iterator[Session]:
    """Use the caller's session (the caller commits) or a dedicated transaction for the background worker."""
    if session is not None:
        yield session
        return
    with SessionLocal.begin() as owned:
        yield owned


def _now(now: Optional[datetime]) -> datetime:
    return now or datetime.now(timezone.utc).replace(tzinfo=None)


def release_expired_booking_holds(now: datetime | None = None, session: Optional[Session] = None) -> int:
    """Cancel lapsed holds (checkout or payment review) once, using row locks to coordinate replicas."""
    now = _now(now)
    released = 0
    with _session_scope(session) as db:
        statement = (
            select(Booking)
            .where(
                Booking.status.in_(["Awaiting Approval", "Payment Pending"]),
                Booking.hold_expires_at.is_not(None),
                Booking.hold_expires_at <= now,
                Booking.is_deleted.is_(False),
            )
            .with_for_update(skip_locked=True)
        )
        for booking in db.scalars(statement).all():
            previous = booking.status
            booking.status = "Cancelled"
            booking.hold_expires_at = None
            db.add(BookingStatusHistory(
                booking_id=booking.id,
                from_status=previous,
                to_status="Cancelled",
                changed_by_user_id=None,
                notes="Payment hold expired by the background worker.",
            ))
            released += 1
    return released


def expire_auth_artifacts(now: datetime | None = None, session: Optional[Session] = None) -> dict[str, int]:
    now = _now(now)
    with _session_scope(session) as db:
        sessions = db.query(UserSession).filter(
            UserSession.expires_at <= now,
            UserSession.revoked_at.is_(None),
            UserSession.is_deleted.is_(False),
        ).update({UserSession.revoked_at: now}, synchronize_session=False)
        refresh = db.query(RefreshToken).filter(
            RefreshToken.expires_at <= now,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.is_deleted.is_(False),
        ).update({RefreshToken.revoked_at: now}, synchronize_session=False)
        otp = db.query(OTPVerification).filter(
            OTPVerification.expires_at <= now,
            OTPVerification.consumed_at.is_(None),
            OTPVerification.is_deleted.is_(False),
        ).update({OTPVerification.consumed_at: now}, synchronize_session=False)
    return {"sessions_revoked": sessions, "refresh_tokens_revoked": refresh, "otp_challenges_expired": otp}


def advance_booking_lifecycle(today: date | None = None, session: Optional[Session] = None) -> dict[str, int]:
    """Confirmed → In Execution on the start date, In Execution → Completed after the end date, and T-7/T-1
    renewal reminders. Every reminder is keyed in message_delivery_logs, so re-running a day never repeats one."""
    today = today or datetime.now(IST).date()
    started = completed = reminders = 0
    with _session_scope(session) as db:
        for booking in db.scalars(select(Booking).where(
                Booking.status == "Confirmed", Booking.start_date <= today, Booking.is_deleted.is_(False),
        ).with_for_update(skip_locked=True)).all():
            transition_booking(db, booking, "In Execution", None, "Campaign start date reached.")
            started += 1
        for booking in db.scalars(select(Booking).where(
                Booking.status == "In Execution", Booking.end_date < today, Booking.is_deleted.is_(False),
        ).with_for_update(skip_locked=True)).all():
            transition_booking(db, booking, "Completed", None, "Campaign end date passed.")
            notify_user(db, booking.customer_id, event_type="campaign_completed", title="Campaign completed",
                        body=f"{booking.booking_code} has ended. Share a review of the placement from your customer portal.")
            completed += 1
        for days_left in (7, 1):
            for booking in db.scalars(select(Booking).where(
                    Booking.status == "In Execution", Booking.end_date == today + timedelta(days=days_left),
                    Booking.is_deleted.is_(False))).all():
                key = f"renewal-reminder:{booking.booking_code}:T-{days_left}"
                if db.scalar(select(MessageDeliveryLog.id).where(MessageDeliveryLog.idempotency_key == key)) is not None:
                    continue
                db.add(MessageDeliveryLog(customer_id=booking.customer_id, channel="in_app", template_name="campaign_renewal_reminder",
                                          idempotency_key=key, status="Delivered", retry_count=0))
                notify_user(db, booking.customer_id, event_type="renewal_reminder", title=f"Campaign ends in {days_left} day{'s' if days_left > 1 else ''}",
                            body=f"{booking.booking_code} ends on {booking.end_date.isoformat()}. Request an extension from your customer portal to keep the placement.")
                reminders += 1
        db.flush()
    return {"campaigns_started": started, "campaigns_completed": completed, "renewal_reminders": reminders}


def run_durable_jobs(session: Optional[Session] = None, now: Optional[datetime] = None) -> dict:
    """All database-backed automation in one pass: hold expiry, auth cleanup and the booking lifecycle."""
    now = _now(now)
    return {"booking_holds_released": release_expired_booking_holds(now, session=session),
            **expire_auth_artifacts(now, session=session),
            **advance_booking_lifecycle(session=session)}


def run_cycle(redis: Redis) -> dict:
    task_key = "dreamsadverstings:automation:expiry-cycle"
    lock_token = secrets.token_urlsafe(24)
    if not redis.set(task_key, lock_token, nx=True, ex=90):
        return {"status": "skipped_locked"}
    try:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        result = {"status": "completed", **run_durable_jobs(now=now)}
        logger.info(json.dumps({"event": "worker_cycle", **result, "at": now.isoformat() + "Z"}))
        return result
    except Exception as exc:
        task_id = f"expiry-cycle-{int(time.time() // 30)}"
        with SessionLocal.begin() as session:
            existing = session.scalar(select(BackgroundTaskFailure).where(BackgroundTaskFailure.task_id == task_id))
            if existing is None:
                session.add(BackgroundTaskFailure(
                    task_id=task_id,
                    task_name="expiry_cycle",
                    error_message=type(exc).__name__,
                    attempts=1,
                ))
            else:
                existing.attempts += 1
                existing.error_message = type(exc).__name__
        logger.error(json.dumps({"event": "worker_cycle_failed", "error_type": type(exc).__name__}))
        raise
    finally:
        redis.eval(
            "if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) else return 0 end",
            1,
            task_key,
            lock_token,
        )


def run_local_loop(interval_seconds: int = 30) -> None:
    """Single-process loop for a developer machine: the same jobs, no Redis lock.

    Run one copy only. Production workers keep the Redis lock so several replicas never overlap.
    """
    if settings.APP_ENV.lower() in {"production", "prod"}:
        raise SystemExit("`--local` is for development; production workers coordinate through Redis.")
    logger.info(json.dumps({"event": "worker_local_loop_started", "interval_seconds": interval_seconds}))
    while True:
        try:
            result = run_durable_jobs()
            if any(result.values()):
                logger.info(json.dumps({"event": "worker_cycle", **result}))
        except Exception:
            logger.exception("worker_local_cycle_failed")
        time.sleep(interval_seconds)


def main(argv: Optional[list[str]] = None) -> None:
    import sys

    if "--local" in (sys.argv[1:] if argv is None else argv):
        run_local_loop()
        return
    client = Redis.from_url(settings.REDIS_URL, socket_connect_timeout=5, socket_timeout=5)
    client.ping()
    while True:
        try:
            run_cycle(client)
        except Exception:
            logger.error(json.dumps({"event": "worker_loop_error"}))
        time.sleep(30)


if __name__ == "__main__":
    main()
