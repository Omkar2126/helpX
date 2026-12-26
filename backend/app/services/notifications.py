"""In-app notifications + transactional outbox enqueue for push/realtime delivery."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.models.account import Account
from app.models.enums import AccountRole, AccountStatus
from app.models.notifications import Notification, OutboxMessage

# ── Notification type registry ────────────────────────────────
# type -> (preference group, default title)
TYPE_GROUPS: dict[str, str] = {
    "verification": "verification_updates",
    "qualification": "verification_updates",
    "request": "request_updates",
    "task": "request_updates",
    "dispute": "request_updates",
    "points": "rewards",
    "badge": "rewards",
    "certificate": "rewards",
    "sos": "sos_alerts",
    "safety": "safety_updates",
    "account": "account_updates",
    "admin": "admin_alerts",
}

PREFERENCE_GROUPS = (
    "sos_alerts",
    "request_updates",
    "verification_updates",
    "rewards",
    "safety_updates",
    "account_updates",
    "admin_alerts",
)

DEFAULT_NOTIFICATION_PREFERENCES: dict[str, Any] = {
    "push_enabled": True,
    "in_app": True,
    **{group: True for group in PREFERENCE_GROUPS},
}


def merged_preferences(raw: dict[str, Any] | None) -> dict[str, Any]:
    prefs = dict(DEFAULT_NOTIFICATION_PREFERENCES)
    if raw:
        for key, value in raw.items():
            if key in prefs and isinstance(value, bool):
                prefs[key] = value
    return prefs


def _pref_group(notification_type: str) -> str:
    prefix = notification_type.split(".", 1)[0]
    return TYPE_GROUPS.get(prefix, "account_updates")


def push_allowed(account: Account, notification_type: str) -> bool:
    prefs = merged_preferences(account.notification_preferences)
    if not prefs["push_enabled"]:
        return False
    return bool(prefs.get(_pref_group(notification_type), True))


def enqueue_outbox(db: Session, topic: str, payload: dict[str, Any], *, available_at=None) -> OutboxMessage:
    message = OutboxMessage(
        topic=topic,
        payload=payload,
        available_at=available_at or utcnow(),
    )
    db.add(message)
    return message


def create_notification(
    db: Session,
    account_id: uuid.UUID,
    notification_type: str,
    title: str,
    body: str,
    *,
    data: dict[str, Any] | None = None,
    push: bool = True,
) -> Notification | None:
    """Persist an in-app notification and enqueue a push job when preferences allow.

    Never performs network I/O inside the request transaction.
    """
    account = db.get(Account, account_id)
    if account is None or account.status == AccountStatus.DELETED:
        return None
    # ``in_app`` is the account-level inbox switch: when off, no notification record is
    # created at all (and therefore nothing is pushed for it either). Group switches
    # (sos_alerts, rewards, ...) and ``push_enabled`` gate push delivery per type.
    prefs = merged_preferences(account.notification_preferences)
    if not prefs.get("in_app", True):
        return None

    notification = Notification(
        account_id=account_id,
        type=notification_type,
        title=title[:160],
        body=body,
        data=data or {},
    )
    db.add(notification)
    db.flush()

    if push and push_allowed(account, notification_type):
        enqueue_outbox(db, "push.notification", {"notification_id": str(notification.id)})
    return notification


def notify_admins(
    db: Session,
    notification_type: str,
    title: str,
    body: str,
    *,
    data: dict[str, Any] | None = None,
    push: bool = True,
) -> int:
    admin_ids = db.scalars(
        select(Account.id).where(
            Account.role == AccountRole.ADMIN, Account.status == AccountStatus.ACTIVE
        )
    ).all()
    count = 0
    for admin_id in admin_ids:
        created = create_notification(db, admin_id, notification_type, title, body, data=data, push=push)
        if created is not None:
            count += 1
    return count
