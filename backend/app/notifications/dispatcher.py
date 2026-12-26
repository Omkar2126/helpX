"""Transactional-outbox dispatcher.

The API only ever writes rows to ``outbox_messages`` inside its DB transaction.
This module (run by ``app.workers.run_worker`` in a loop, or by tests) claims
pending messages with ``FOR UPDATE SKIP LOCKED`` (MySQL InnoDB; SQLite ignores
the clause) and performs the external I/O: Expo push delivery. The
trusted-contact SOS hand-off (``sos.trusted_contact``) has no SMS gateway: its
outbox row is acknowledged as an explicit skip and nothing claims a message was
sent. There is no Redis pub/sub; clients receive updates by polling the REST
notification endpoints, and ``realtime.event`` rows are acknowledged without any
external broadcast.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import utcnow
from app.models.account import Account
from app.models.enums import (
    AlertRecipientStatus,
    DeliveryStatus,
    OutboxStatus,
)
from app.models.notifications import (
    Notification,
    NotificationDelivery,
    OutboxMessage,
    PushDevice,
)
from app.models.sos import SosAlertRecipient
from app.notifications.push import PushMessage, PushResult, PushSender, get_push_sender
from app.services.notifications import push_allowed

logger = logging.getLogger(__name__)

_DEVICE_DEACTIVATE_AFTER = 10


def _sender_for_provider(provider: str, override: PushSender | None) -> PushSender:
    if override is not None:
        return override
    settings = get_settings()
    if settings.PUSH_PROVIDER == "expo":
        # Expo Push (Expo relays to FCM/APNs on the device side).
        return get_push_sender(provider)
    return get_push_sender("log")


def _failure_backoff(attempts: int) -> timedelta:
    seconds = min(3600, 15 * (2 ** max(0, attempts - 1)))
    return timedelta(seconds=seconds)


def _deliver_push(
    db: Session,
    notification_id: uuid.UUID,
    *,
    sender: PushSender | None,
    now: datetime,
) -> dict[str, int]:
    stats = {"delivered": 0, "failed": 0, "invalid": 0, "skipped": 0}
    notification = db.get(Notification, notification_id)
    if notification is None:
        return stats
    account = db.get(Account, notification.account_id)
    if account is None or account.status.value in ("deleted", "suspended", "pending_deletion"):
        stats["skipped"] += 1
        return stats
    if not push_allowed(account, notification.type):
        stats["skipped"] += 1
        return stats

    devices = list(
        db.scalars(
            select(PushDevice).where(
                PushDevice.account_id == account.id, PushDevice.is_active.is_(True)
            )
        ).all()
    )
    if not devices:
        stats["skipped"] += 1
        return stats

    by_provider: dict[str, list[PushDevice]] = {}
    for device in devices:
        by_provider.setdefault(device.provider.value, []).append(device)

    results_by_token: dict[str, PushResult] = {}
    for provider, provider_devices in by_provider.items():
        messages = [
            PushMessage(
                token=device.token,
                title=notification.title,
                body=notification.body,
                data=dict(notification.data or {}),
            )
            for device in provider_devices
        ]
        try:
            results = _sender_for_provider(provider, sender).send(messages)
        except Exception as exc:  # never let a provider bug kill the batch
            logger.warning("push provider %s raised %s", provider, exc)
            results = [
                PushResult(token=m.token, ok=False, error=f"provider error: {exc.__class__.__name__}")
                for m in messages
            ]
        for result in results:
            results_by_token[result.token] = result

    any_sent = False
    any_attempted = False
    for device in devices:
        result = results_by_token.get(device.token)
        if result is None:
            result = PushResult(token=device.token, ok=False, error="no result from provider")
        any_attempted = True
        if result.ok:
            any_sent = True
            status = DeliveryStatus.SENT
            device.failure_count = 0
            device.last_seen_at = now
            stats["delivered"] += 1
        elif result.invalid_token:
            status = DeliveryStatus.INVALID_TOKEN
            device.is_active = False
            device.failure_count = int(device.failure_count or 0) + 1
            stats["invalid"] += 1
        else:
            status = DeliveryStatus.FAILED
            device.failure_count = int(device.failure_count or 0) + 1
            if device.failure_count >= _DEVICE_DEACTIVATE_AFTER:
                device.is_active = False
            stats["failed"] += 1
        db.add(
            NotificationDelivery(
                notification_id=notification.id,
                device_id=device.id,
                provider=device.provider.value,
                status=status,
                attempts=max(1, int(device.failure_count or 0) + 1),
                error=result.error[:500] if result.error else None,
                sent_at=now if result.ok else None,
            )
        )

    # Reflect delivery outcome on any SOS alert rows tied to this notification.
    sos_rows = db.scalars(
        select(SosAlertRecipient).where(SosAlertRecipient.notification_id == notification.id)
    ).all()
    if sos_rows and any_attempted:
        for row in sos_rows:
            if row.status != AlertRecipientStatus.QUEUED:
                continue
            row.attempts = int(row.attempts or 0) + 1
            if any_sent:
                row.status = AlertRecipientStatus.SENT
                row.sent_at = now
                row.last_error = None
            else:
                only_invalid = all(
                    (results_by_token.get(d.token) is None or results_by_token[d.token].invalid_token)
                    for d in devices
                )
                row.last_error = "; ".join(
                    sorted({r.error for r in results_by_token.values() if r.error})
                )[:500] or "push delivery failed"
                row.status = (
                    AlertRecipientStatus.INVALID_TOKEN if only_invalid else AlertRecipientStatus.FAILED
                )
    db.flush()
    return stats


def _handle_message(
    db: Session,
    message: OutboxMessage,
    *,
    sender: PushSender | None,
    now: datetime,
) -> tuple[bool, dict[str, int] | None, str | None]:
    """Return (success, stats, error)."""
    topic = message.topic
    payload = message.payload or {}
    if topic == "push.notification":
        raw_id = payload.get("notification_id")
        try:
            notification_id = uuid.UUID(str(raw_id))
        except (TypeError, ValueError):
            return False, None, "invalid notification_id"
        stats = _deliver_push(db, notification_id, sender=sender, now=now)
        # A push with no active devices/preferences is complete, not a failure.
        return True, stats, None
    if topic == "realtime.event":
        # No Redis/pub-sub bridge and no server-push WebSocket relay: the in-app
        # notification row is already persisted for polling clients, so the
        # outbox row is acknowledged (never retried forever) without delivery.
        return True, {"realtime_polled": 1}, None
    if topic == "sos.trusted_contact":
        # No SMS gateway is integrated. Record the attempt honestly, log it and
        # complete the job; never retry forever or pretend a message was sent.
        logger.warning(
            "sos.trusted_contact not delivered (no SMS gateway integrated): sos=%s",
            payload.get("sos_event_id"),
        )
        return True, {"sms_skipped_no_gateway": 1}, None
    return False, None, f"unknown outbox topic '{topic}'"


def process_outbox_batch(
    db: Session,
    *,
    limit: int = 20,
    sender: PushSender | None = None,
    now: datetime | None = None,
    topics: list[str] | None = None,
) -> dict[str, int]:
    """Claim and process one batch of due outbox messages.

    The caller owns the transaction boundary; this function flushes but never
    commits, so it composes with the worker's per-message commits and with tests.
    ``sender`` overrides the configured push provider (tests).
    """
    from app.services.settings import get_setting

    now = now or utcnow()
    max_attempts = int(get_setting(db, "outbox_max_attempts"))
    stmt = (
        select(OutboxMessage)
        .where(
            OutboxMessage.status == OutboxStatus.PENDING,
            OutboxMessage.available_at <= now,
        )
        .order_by(OutboxMessage.available_at.asc(), OutboxMessage.created_at.asc())
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    if topics:
        stmt = stmt.where(OutboxMessage.topic.in_(topics))
    messages = list(db.scalars(stmt).all())
    summary = {"processed": 0, "done": 0, "retried": 0, "failed": 0}

    for message in messages:
        message.status = OutboxStatus.PROCESSING
        message.attempts = int(message.attempts or 0) + 1
    if messages:
        db.flush()

    for message in messages:
        summary["processed"] += 1
        try:
            ok, stats, error = _handle_message(db, message, sender=sender, now=now)
        except Exception as exc:  # defensive: isolate a bad message
            logger.exception("outbox message %s crashed", message.id)
            ok, stats, error = False, None, f"{exc.__class__.__name__}: {exc}"[:500]
        if ok:
            message.status = OutboxStatus.DONE
            message.processed_at = now
            message.last_error = None
            summary["done"] += 1
            if stats and (stats.get("delivered") or stats.get("failed") or stats.get("invalid")):
                logger.info("outbox push %s result=%s", message.id, stats)
        elif message.attempts >= max_attempts:
            message.status = OutboxStatus.FAILED
            message.last_error = (error or "processing failed")[:500]
            message.processed_at = now
            summary["failed"] += 1
        else:
            message.status = OutboxStatus.PENDING
            message.last_error = (error or "processing failed")[:500]
            message.available_at = now + _failure_backoff(message.attempts)
            summary["retried"] += 1
    if messages:
        db.flush()
    return summary


def prune_finished_outbox(db: Session, *, older_than_days: int = 14, now: datetime | None = None) -> int:
    """Delete DONE/FAILED outbox rows older than the retention window."""
    from sqlalchemy import delete

    now = now or utcnow()
    cutoff = now - timedelta(days=older_than_days)
    result = db.execute(
        delete(OutboxMessage).where(
            OutboxMessage.status.in_([OutboxStatus.DONE, OutboxStatus.FAILED]),
            or_(OutboxMessage.processed_at <= cutoff, OutboxMessage.created_at <= cutoff),
        )
    )
    return int(result.rowcount or 0)
