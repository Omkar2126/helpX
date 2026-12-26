"""In-app notifications, preferences, push devices, outbox delivery and the realtime socket."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from fastapi import WebSocketDisconnect
from sqlalchemy import func, select
from starlette.websockets import WebSocketDisconnect as StarletteWSDisconnect

from app.core.time import utcnow
from app.models.enums import DeliveryStatus, OutboxStatus, PushPlatform, PushProvider
from app.models.notifications import (
    Notification,
    NotificationDelivery,
    OutboxMessage,
    PushDevice,
)
from app.notifications.dispatcher import process_outbox_batch, prune_finished_outbox
from app.notifications.push import PushMessage, PushResult
from tests.conftest import API, issue_dev_token


class RecordingSender:
    """Deterministic in-process push provider stub for outbox tests."""

    def __init__(self, *, invalid_tokens: set[str] | None = None, failing: bool = False) -> None:
        self.invalid_tokens = set(invalid_tokens or set())
        self.failing = failing
        self.calls: list[list[PushMessage]] = []

    @property
    def messages(self) -> list[PushMessage]:
        return [m for call in self.calls for m in call]

    def send(self, messages: list[PushMessage]) -> list[PushResult]:
        self.calls.append(list(messages))
        results: list[PushResult] = []
        for m in messages:
            if m.token in self.invalid_tokens:
                results.append(
                    PushResult(token=m.token, ok=False, invalid_token=True, error="DeviceNotRegistered")
                )
            elif self.failing:
                results.append(PushResult(token=m.token, ok=False, error="provider 503"))
            else:
                results.append(PushResult(token=m.token, ok=True))
        return results


def _register_device(api, actor, token: str = "ExponentPushToken[device-0001]", **overrides) -> dict:
    body = {"platform": "android", "provider": "expo", "token": token, "device_id": "pixel-8", **overrides}
    response = api.post("/devices", actor, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def _inbox(api, actor, **params) -> dict:
    response = api.get("/notifications", actor, params=params or None)
    assert response.status_code == 200, response.text
    return response.json()


def _account_notifications(db, account_id: str) -> list[Notification]:
    db.expire_all()
    return list(
        db.scalars(
            select(Notification)
            .where(Notification.account_id == uuid.UUID(account_id))
            .order_by(Notification.created_at.asc())
        ).all()
    )


def _outbox(db, **filters) -> list[OutboxMessage]:
    db.expire_all()
    stmt = select(OutboxMessage).order_by(OutboxMessage.created_at.asc())
    for key, value in filters.items():
        stmt = stmt.where(getattr(OutboxMessage, key) == value)
    return list(db.scalars(stmt).all())


PREFS_KEYS = {
    "push_enabled",
    "in_app",
    "sos_alerts",
    "request_updates",
    "verification_updates",
    "rewards",
    "safety_updates",
    "account_updates",
    "admin_alerts",
}


# ── Inbox, read state, preferences ──────────────────────────────
def test_inbox_read_state_and_preferences(api, admin, citizen, volunteer):
    api.complete_full_task(citizen, volunteer)
    inbox = _inbox(api, volunteer)
    assert set(inbox) == {"items", "total", "page", "page_size", "unread"}
    assert inbox["total"] == len(inbox["items"]) == inbox["unread"] >= 3
    types = {item["type"] for item in inbox["items"]}
    assert {"task.completion_confirmed", "points.awarded", "badge.earned"}.issubset(types)
    for item in inbox["items"]:
        assert {"id", "type", "title", "body", "data", "created_at", "read_at"} <= set(item)
        assert item["read_at"] is None
        assert isinstance(item["data"], dict)

    # All unread; unread_only returns the same set.
    unread_only = _inbox(api, volunteer, unread_only=True)
    assert unread_only["total"] == inbox["total"]

    # Another account never sees these notifications.
    other_inbox = _inbox(api, citizen)
    other_ids = {item["id"] for item in other_inbox["items"]}
    assert not other_ids & {item["id"] for item in inbox["items"]}
    citizen_types = {item["type"] for item in other_inbox["items"]}
    assert {"request.new_offer", "request.volunteer_selected", "task.awaiting_confirmation"}.issubset(
        citizen_types
    )
    # The citizen confirmed their own task, so they are not sent a redundant "completed" notification.
    assert "task.completion_confirmed" not in citizen_types

    # Mark one as read.
    target = inbox["items"][0]
    stranger = api.ready_citizen(admin, "notif-stranger")
    stolen = api.post(f"/notifications/{target['id']}/read", stranger)
    assert stolen.status_code == 404
    assert stolen.json()["error"]["code"] == "NOTIFICATION_NOT_FOUND"

    marked = api.post(f"/notifications/{target['id']}/read", volunteer)
    assert marked.status_code == 200, marked.text
    assert marked.json()["read_at"] is not None
    first_read_at = marked.json()["read_at"]

    # Idempotent: reading again keeps the original timestamp.
    again = api.post(f"/notifications/{target['id']}/read", volunteer)
    assert again.status_code == 200
    assert again.json()["read_at"] == first_read_at

    after_one = _inbox(api, volunteer)
    assert after_one["unread"] == inbox["unread"] - 1
    assert after_one["total"] == inbox["total"]
    assert _inbox(api, volunteer, unread_only=True)["total"] == inbox["unread"] - 1
    assert target["id"] not in {item["id"] for item in _inbox(api, volunteer, unread_only=True)["items"]}

    # Pagination: newest first.
    page = _inbox(api, volunteer, page=1, page_size=2)
    assert page["page"] == 1
    assert page["page_size"] == 2
    assert len(page["items"]) == 2
    assert page["total"] == inbox["total"]
    assert page["unread"] == after_one["unread"]
    assert page["items"][0]["id"] == after_one["items"][0]["id"]
    assert page["items"][1]["id"] == after_one["items"][1]["id"]
    page_two = _inbox(api, volunteer, page=2, page_size=2)
    assert page_two["items"][0]["id"] == after_one["items"][2]["id"]
    assert _inbox(api, volunteer, page=99, page_size=100)["items"] == []

    # Invalid pagination is rejected.
    assert api.get("/notifications?page=0", volunteer).status_code == 422
    assert api.get("/notifications?page_size=1000", volunteer).status_code == 422

    # Unknown notification id.
    unknown = api.post(f"/notifications/{uuid.uuid4()}/read", volunteer)
    assert unknown.status_code == 404

    # read-all marks everything and reports how many changed.
    read_all = api.post("/notifications/read-all", volunteer)
    assert read_all.status_code == 200, read_all.text
    assert read_all.json()["code"] == "READ_ALL"
    assert f"Marked {after_one['unread']} notification" in read_all.json()["message"]
    final = _inbox(api, volunteer)
    assert final["unread"] == 0
    assert all(item["read_at"] is not None for item in final["items"])
    assert _inbox(api, volunteer, unread_only=True)["items"] == []
    idempotent = api.post("/notifications/read-all", volunteer)
    assert idempotent.json()["message"].startswith("Marked 0 notification")

    # ── Preferences ────────────────────────────────────────────
    defaults = api.get("/notifications/preferences", volunteer)
    assert defaults.status_code == 200
    assert defaults.json() == {key: True for key in PREFS_KEYS}
    assert api.get("/notifications/preferences").status_code == 401

    wanted = {key: True for key in PREFS_KEYS}
    wanted.update({"push_enabled": False, "rewards": False, "safety_updates": False, "in_app": False})
    saved = api.put("/notifications/preferences", volunteer, json=wanted)
    assert saved.status_code == 200, saved.text
    assert saved.json() == wanted
    assert api.get("/notifications/preferences", volunteer).json() == wanted
    # Preferences are per-account.
    assert api.get("/notifications/preferences", citizen).json() == {key: True for key in PREFS_KEYS}

    # PUT replaces the whole document: omitted keys fall back to defaults.
    partial = api.put("/notifications/preferences", volunteer, json={"rewards": False})
    assert partial.status_code == 200
    assert partial.json()["rewards"] is False
    assert partial.json()["push_enabled"] is True
    assert partial.json()["in_app"] is True
    assert partial.json()["sos_alerts"] is True
    unknown_field = api.put("/notifications/preferences", volunteer, json={"sms_alerts": True})
    assert unknown_field.status_code == 422
    wrong_type = api.put("/notifications/preferences", volunteer, json={"rewards": "maybe"})
    assert wrong_type.status_code == 422


def test_preferences_gate_notification_creation_and_push(api, admin, citizen, volunteer, db):
    device = _register_device(api, volunteer, token="ExponentPushToken[prefs-vol-0001]")

    # Rewards push off, inbox on: reward notifications are recorded in-app but never queued for push.
    prefs = {key: True for key in PREFS_KEYS}
    prefs["rewards"] = False
    assert api.put("/notifications/preferences", volunteer, json=prefs).status_code == 200

    result = api.complete_full_task(citizen, volunteer)
    vol_rows = _account_notifications(db, volunteer.id)
    vol_types = {n.type for n in vol_rows}
    assert {"task.assigned", "task.completion_confirmed", "points.awarded", "badge.earned"}.issubset(vol_types)
    queued_ids = {
        uuid.UUID(m.payload["notification_id"]) for m in _outbox(db, topic="push.notification")
    }
    # Reward-group notifications stay out of the push queue...
    reward_rows = [n for n in vol_rows if n.type in ("points.awarded", "badge.earned")]
    assert reward_rows
    assert not queued_ids & {n.id for n in reward_rows}
    # ...while request/task updates for the same volunteer are still pushed.
    task_rows = [n for n in vol_rows if n.type in ("task.completion_confirmed", "task.assigned")]
    assert task_rows
    assert queued_ids & {n.id for n in task_rows}
    # The citizen's request updates are still queued for push.
    citizen_rows = _account_notifications(db, citizen.id)
    assert queued_ids & {n.id for n in citizen_rows}
    assert result["request_id"]

    # Now turn push entirely off for the citizen: their new notifications create no outbox jobs.
    off = {key: True for key in PREFS_KEYS}
    off["push_enabled"] = False
    assert api.put("/notifications/preferences", citizen, json=off).status_code == 200
    old_citizen_ids = {n.id for n in citizen_rows}
    before_queued = {
        uuid.UUID(m.payload["notification_id"]) for m in _outbox(db, topic="push.notification")
    }
    second = api.complete_full_task(citizen, volunteer)
    assert second["request_id"]
    after_queued = {
        uuid.UUID(m.payload["notification_id"]) for m in _outbox(db, topic="push.notification")
    }
    new_citizen_ids = {n.id for n in _account_notifications(db, citizen.id)} - old_citizen_ids
    assert new_citizen_ids  # the citizen still has in-app records
    assert not (after_queued & new_citizen_ids)
    # The volunteer's own push-enabled notifications were still queued during that flow.
    assert after_queued - before_queued

    # in_app off is a full inbox mute for that account: no notification rows are created.
    muted_vol = api.ready_volunteer(admin, "muted-vol", skills=["household_chores"])
    muted = {key: True for key in PREFS_KEYS}
    muted["in_app"] = False
    assert api.put("/notifications/preferences", muted_vol, json=muted).status_code == 200
    pre_existing = {n.id for n in _account_notifications(db, muted_vol.id)}
    inbox_before = {item["id"] for item in _inbox(api, muted_vol)["items"]}
    assert inbox_before == {str(i) for i in pre_existing}
    api.complete_full_task(citizen, muted_vol)
    assert {n.id for n in _account_notifications(db, muted_vol.id)} == pre_existing
    assert {item["id"] for item in _inbox(api, muted_vol)["items"]} == inbox_before
    assert device["id"]  # earlier device registration was independent of preferences


# ── Push devices ────────────────────────────────────────────────
def test_push_devices_registration_rotation_and_deactivation(api, admin, citizen, volunteer):
    assert api.get("/devices").status_code == 401

    first = _register_device(api, volunteer, token="ExponentPushToken[vol-phone-0001]", device_id="pixel-8")
    assert first["platform"] == "android"
    assert first["provider"] == "expo"
    assert first["device_id"] == "pixel-8"
    assert first["is_active"] is True
    assert first["failure_count"] == 0
    assert first["last_seen_at"] is not None
    assert "token" not in first  # raw push tokens are never echoed back

    second = _register_device(
        api,
        volunteer,
        token="ExponentPushToken[vol-tablet-0002]",
        platform="ios",
        provider="expo",
        device_id="ipad",
    )
    assert second["platform"] == "ios"
    assert second["provider"] == "expo"
    listed = api.get("/devices", volunteer).json()
    assert {d["id"] for d in listed} == {first["id"], second["id"]}

    # Re-registering the same token for the same account refreshes it rather than duplicating.
    refreshed = _register_device(
        api, volunteer, token="ExponentPushToken[vol-phone-0001]", device_id="pixel-8a"
    )
    assert refreshed["id"] == first["id"]
    assert refreshed["device_id"] == "pixel-8a"
    assert len(api.get("/devices", volunteer).json()) == 2

    # Registering an existing token from another account moves ownership (shared-device logout/login).
    moved = _register_device(
        api, citizen, token="ExponentPushToken[vol-tablet-0002]", provider="expo", platform="android"
    )
    assert moved["id"] == second["id"]
    assert {d["id"] for d in api.get("/devices", citizen).json()} == {second["id"]}
    assert {d["id"] for d in api.get("/devices", volunteer).json()} == {first["id"]}

    # Validation.
    short_token = api.post(
        "/devices", volunteer, json={"platform": "android", "provider": "expo", "token": "short"}
    )
    assert short_token.status_code == 422
    bad_provider = api.post(
        "/devices",
        volunteer,
        json={"platform": "android", "provider": "apns", "token": "ExponentPushToken[long-enough]"},
    )
    assert bad_provider.status_code == 422
    bad_platform = api.post(
        "/devices",
        volunteer,
        json={"platform": "windows", "provider": "expo", "token": "ExponentPushToken[long-enough]"},
    )
    assert bad_platform.status_code == 422
    extra_field = api.post(
        "/devices",
        volunteer,
        json={
            "platform": "android",
            "provider": "expo",
            "token": "ExponentPushToken[long-enough]",
            "account_id": citizen.id,
        },
    )
    assert extra_field.status_code == 422

    # Only the owner can deactivate a device.
    stolen = api.delete(f"/devices/{first['id']}", citizen)
    assert stolen.status_code == 404
    assert stolen.json()["error"]["code"] == "DEVICE_NOT_FOUND"
    assert api.delete(f"/devices/{uuid.uuid4()}", volunteer).status_code == 404

    removed = api.delete(f"/devices/{first['id']}", volunteer)
    assert removed.status_code == 200, removed.text
    assert removed.json()["code"] == "DEVICE_DEACTIVATED"
    assert api.get("/devices", volunteer).json() == []
    # Deactivated rows stay owned by the account; another account cannot delete them.
    assert api.delete(f"/devices/{first['id']}", citizen).status_code == 404

    # Re-registering a deactivated token reactivates the same row.
    back = _register_device(api, volunteer, token="ExponentPushToken[vol-phone-0001]")
    assert back["id"] == first["id"]
    assert back["is_active"] is True


# ── Outbox delivery ─────────────────────────────────────────────
def test_outbox_push_delivery_success_invalid_token_and_failure(api, admin, citizen, volunteer, db):
    token = "ExponentPushToken[deliver-vol-0001]"
    device = _register_device(api, volunteer, token=token)

    api.complete_full_task(citizen, volunteer)
    queued = _outbox(db, topic="push.notification", status=OutboxStatus.PENDING)
    vol_rows = _account_notifications(db, volunteer.id)
    vol_row_ids = {n.id for n in vol_rows}
    vol_jobs = [m for m in queued if uuid.UUID(m.payload["notification_id"]) in vol_row_ids]
    assert len(vol_jobs) == len(vol_rows) >= 3
    assert len(queued) > len(vol_jobs)  # the citizen also has notification jobs queued

    sender = RecordingSender()
    summary = process_outbox_batch(db, limit=100, sender=sender, topics=["push.notification"])
    db.commit()
    assert summary == {"processed": len(queued), "done": len(queued), "retried": 0, "failed": 0}

    # Every volunteer notification was pushed to the registered device exactly once.
    vol_messages = [m for m in sender.messages if m.token == token]
    assert len(vol_messages) == len(vol_rows)
    titles = {m.title for m in vol_messages}
    assert titles == {n.title for n in vol_rows}
    assert all(m.body for m in vol_messages)

    def _deliveries(notification_id: uuid.UUID) -> list[NotificationDelivery]:
        db.expire_all()
        return list(
            db.scalars(
                select(NotificationDelivery).where(NotificationDelivery.notification_id == notification_id)
            ).all()
        )

    for row in vol_rows:
        rows = _deliveries(row.id)
        assert len(rows) == 1
        delivery = rows[0]
        assert delivery.status == DeliveryStatus.SENT
        assert delivery.provider == "expo"
        assert delivery.device_id == uuid.UUID(device["id"])
        assert delivery.attempts == 1
        assert delivery.sent_at is not None
        assert delivery.error is None

    # Jobs are marked done, never retried.
    for job in _outbox(db, topic="push.notification"):
        assert job.status == OutboxStatus.DONE
        assert job.attempts == 1
        assert job.processed_at is not None
        assert job.last_error is None

    # Nothing left in the push queue (and other topics were not touched by this filtered run).
    assert process_outbox_batch(db, limit=100, sender=sender, topics=["push.notification"]) == {
        "processed": 0,
        "done": 0,
        "retried": 0,
        "failed": 0,
    }

    # ── Invalid token: device deactivated, delivery recorded as invalid, job done ──
    bad_vol = api.ready_volunteer(admin, "push-invalid-vol", skills=["household_chores"])
    bad_token = "ExponentPushToken[invalid-token-0002]"
    bad_device = _register_device(api, bad_vol, token=bad_token)
    pre_bad = {n.id for n in _account_notifications(db, bad_vol.id)}
    api.complete_full_task(citizen, bad_vol)
    bad_rows = [n for n in _account_notifications(db, bad_vol.id) if n.id not in pre_bad]
    assert {"task.completion_confirmed", "points.awarded", "badge.earned"}.issubset({n.type for n in bad_rows})
    bad_sender = RecordingSender(invalid_tokens={bad_token})
    pending = _outbox(db, topic="push.notification", status=OutboxStatus.PENDING)
    pending_ids = [uuid.UUID(m.payload["notification_id"]) for m in pending]
    deliveries_before = {d.id for d in db.scalars(select(NotificationDelivery)).all()}
    summary = process_outbox_batch(db, limit=100, sender=bad_sender, topics=["push.notification"])
    db.commit()
    assert summary == {"processed": len(pending), "done": len(pending), "retried": 0, "failed": 0}

    db.expire_all()
    device_row = db.get(PushDevice, uuid.UUID(bad_device["id"]))
    assert device_row.is_active is False
    new_deliveries = [
        d for d in db.scalars(select(NotificationDelivery)).all() if d.id not in deliveries_before
    ]
    bad_device_id = uuid.UUID(bad_device["id"])
    bad_new = [d for d in new_deliveries if d.device_id == bad_device_id]
    # The invalid token is recorded once; the device is then inactive for every later push.
    assert len(bad_new) == 1
    delivery = bad_new[0]
    assert delivery.notification_id in pending_ids
    assert delivery.status == DeliveryStatus.INVALID_TOKEN
    assert delivery.error == "DeviceNotRegistered"
    assert delivery.sent_at is None
    assert device_row.failure_count == 1
    # The later completion notifications were skipped after the device was deactivated.
    assert all(_deliveries(row.id) == [] for row in bad_rows)

    # With no active devices the next notification is skipped silently: job done, no delivery row.
    bad_batch_ids = {n.id for n in _account_notifications(db, bad_vol.id)}
    api.complete_full_task(citizen, bad_vol)
    newer = [n for n in _account_notifications(db, bad_vol.id) if n.id not in bad_batch_ids]
    assert len(newer) >= 3
    assert all(n.id not in {r.id for r in bad_rows} for n in newer)
    bad_calls_before = sum(
        1 for call in bad_sender.calls for m in call if m.token == bad_token
    )
    pending = _outbox(db, topic="push.notification", status=OutboxStatus.PENDING)
    newer_ids = {n.id for n in newer}
    pending_newer = [
        m for m in pending if uuid.UUID(m.payload["notification_id"]) in newer_ids
    ]
    assert len(pending_newer) == len(newer)
    summary = process_outbox_batch(db, limit=100, sender=bad_sender, topics=["push.notification"])
    db.commit()
    assert summary == {"processed": len(pending), "done": len(pending), "retried": 0, "failed": 0}
    assert (
        sum(1 for call in bad_sender.calls for m in call if m.token == bad_token)
        == bad_calls_before
    )
    assert all(_deliveries(n.id) == [] for n in newer)

    # ── Transient provider failure: delivery failed, device kept for retry, count resets on success ──
    flaky_vol = api.ready_volunteer(admin, "push-flaky-vol", skills=["household_chores"])
    flaky_token = "ExponentPushToken[flaky-token-0003]"
    flaky_device = _register_device(api, flaky_vol, token=flaky_token)
    pre_flaky = {n.id for n in _account_notifications(db, flaky_vol.id)}
    api.complete_full_task(citizen, flaky_vol)
    flaky_rows = [n for n in _account_notifications(db, flaky_vol.id) if n.id not in pre_flaky]
    assert len(flaky_rows) >= 3
    failing = RecordingSender(failing=True)
    pending = _outbox(db, topic="push.notification", status=OutboxStatus.PENDING)
    flaky_pending = [
        uuid.UUID(m.payload["notification_id"])
        for m in pending
        if db.get(Notification, uuid.UUID(m.payload["notification_id"])).account_id
        == uuid.UUID(flaky_vol.id)
    ]
    summary = process_outbox_batch(db, limit=100, sender=failing, topics=["push.notification"])
    db.commit()
    assert summary == {"processed": len(pending), "done": len(pending), "retried": 0, "failed": 0}

    db.expire_all()
    device_row = db.get(PushDevice, uuid.UUID(flaky_device["id"]))
    assert device_row.is_active is True
    assert device_row.failure_count == len(flaky_pending)
    assert 0 < device_row.failure_count < 10
    for row in flaky_rows:
        delivery = _deliveries(row.id)[0]
        assert delivery.status == DeliveryStatus.FAILED
        assert delivery.error == "provider 503"
        assert delivery.sent_at is None
        assert delivery.attempts >= 2  # 1 initial attempt + recorded failures

    # A later successful delivery resets the consecutive failure counter.
    api.complete_full_task(citizen, flaky_vol)
    pending = _outbox(db, topic="push.notification", status=OutboxStatus.PENDING)
    assert pending
    summary = process_outbox_batch(db, limit=100, sender=RecordingSender(), topics=["push.notification"])
    db.commit()
    assert summary["done"] == len(pending)
    db.expire_all()
    device_row = db.get(PushDevice, uuid.UUID(flaky_device["id"]))
    assert device_row.failure_count == 0
    assert device_row.is_active is True


def test_outbox_retry_backoff_permanent_failure_and_other_topics(api, admin, db):
    # Lower the retry ceiling through the admin API to exercise the terminal state quickly.
    patched = api.patch("/admin/settings/outbox_max_attempts", admin, json={"value": 2})
    assert patched.status_code == 200, patched.text

    bogus = OutboxMessage(topic="bogus.topic", payload={"hello": "world"})
    db.add(bogus)
    db.commit()
    assert bogus.status == OutboxStatus.PENDING

    now = utcnow()
    first = process_outbox_batch(db, topics=["bogus.topic"], now=now)
    db.commit()
    assert first == {"processed": 1, "done": 0, "retried": 1, "failed": 0}
    db.expire_all()
    row = db.get(OutboxMessage, bogus.id)
    assert row.status == OutboxStatus.PENDING
    assert row.attempts == 1
    assert row.last_error == "unknown outbox topic 'bogus.topic'"
    assert row.available_at >= now + timedelta(seconds=15)
    assert row.processed_at is None

    # Not due yet: skipped without consuming an attempt.
    assert process_outbox_batch(db, topics=["bogus.topic"], now=now + timedelta(seconds=5))["processed"] == 0
    db.expire_all()
    assert db.get(OutboxMessage, bogus.id).attempts == 1

    # Once due again the second failure is terminal (outbox_max_attempts = 2).
    second = process_outbox_batch(db, topics=["bogus.topic"], now=now + timedelta(seconds=16))
    db.commit()
    assert second == {"processed": 1, "done": 0, "retried": 0, "failed": 1}
    db.expire_all()
    row = db.get(OutboxMessage, bogus.id)
    assert row.status == OutboxStatus.FAILED
    assert row.attempts == 2
    assert row.processed_at is not None
    assert "bogus.topic" in row.last_error
    # Terminal failures are never picked up again.
    assert process_outbox_batch(db, now=now + timedelta(hours=2))["processed"] == 0

    # A malformed payload is rejected without crashing the batch.
    malformed = OutboxMessage(topic="push.notification", payload={"notification_id": "not-a-uuid"})
    db.add(malformed)
    db.commit()
    malformed_now = utcnow()
    summary = process_outbox_batch(db, topics=["push.notification"], now=malformed_now)
    db.commit()
    assert summary == {"processed": 1, "done": 0, "retried": 1, "failed": 0}
    db.expire_all()
    bad_row = db.get(OutboxMessage, malformed.id)
    assert bad_row.last_error == "invalid notification_id"
    assert bad_row.status == OutboxStatus.PENDING
    assert bad_row.attempts == 1

    # Realtime events and trusted-contact SMS hand-offs complete without external providers.
    realtime = OutboxMessage(
        topic="realtime.event",
        payload={"event": "request.new", "data": {"request_id": "x"}, "account_ids": ["a"]},
    )
    sms = OutboxMessage(topic="sos.trusted_contact", payload={"sos_event_id": str(uuid.uuid4()), "phone": "+919812345678"})
    db.add_all([realtime, sms])
    db.commit()
    provider_now = utcnow()
    summary = process_outbox_batch(db, topics=["realtime.event", "sos.trusted_contact"], now=provider_now)
    db.commit()
    assert summary == {"processed": 2, "done": 2, "retried": 0, "failed": 0}
    db.expire_all()
    for message in (db.get(OutboxMessage, realtime.id), db.get(OutboxMessage, sms.id)):
        assert message.status == OutboxStatus.DONE
        assert message.processed_at is not None
        assert message.last_error is None

    # The SMS row is honestly completed without being marked as delivered by a gateway.
    sms_row = db.get(OutboxMessage, sms.id)
    assert sms_row.status == OutboxStatus.DONE
    assert db.scalar(select(func.count()).select_from(NotificationDelivery)) == 0

    # Limit caps how many messages one batch claims.
    burst = [OutboxMessage(topic="realtime.event", payload={"event": "ping"}) for _ in range(3)]
    db.add_all(burst)
    db.commit()
    burst_now = utcnow()
    assert process_outbox_batch(db, limit=2, topics=["realtime.event"], now=burst_now) == {
        "processed": 2,
        "done": 2,
        "retried": 0,
        "failed": 0,
    }
    db.commit()
    assert process_outbox_batch(db, limit=2, topics=["realtime.event"], now=burst_now)["processed"] == 1
    db.commit()

    # Retention pruning removes finished rows older than the window but keeps pending ones.
    pending = OutboxMessage(topic="realtime.event", payload={"event": "keep-me"})
    db.add(pending)
    db.commit()
    later = utcnow() + timedelta(days=30)
    bogus_id, sms_id, pending_id, malformed_id = bogus.id, sms.id, pending.id, malformed.id
    burst_ids = [m.id for m in burst]
    removed = prune_finished_outbox(db, older_than_days=14, now=later)
    db.commit()
    assert removed >= 4
    db.expire_all()
    remaining_ids = set(db.scalars(select(OutboxMessage.id)).all())
    assert pending_id in remaining_ids
    assert malformed_id in remaining_ids  # still pending (retry scheduled)
    assert bogus_id not in remaining_ids
    assert sms_id not in remaining_ids
    assert all(bid not in remaining_ids for bid in burst_ids)
    assert pending.topic == "realtime.event"


# ── Realtime websocket ──────────────────────────────────────────
def test_websocket_authentication_and_ping(client, api, admin, citizen, volunteer):
    def _ws_url(token: str | None = None) -> str:
        return f"{API}/ws" + (f"?token={token}" if token else "")

    # No token.
    with pytest.raises(WebSocketDisconnect) as excinfo:
        with client.websocket_connect(_ws_url()) as ws:
            ws.receive_json()
    assert excinfo.value.code == 4401

    # Garbage token.
    with pytest.raises(StarletteWSDisconnect) as excinfo:
        with client.websocket_connect(_ws_url("not-a-real-token")) as ws:
            ws.receive_json()
    assert excinfo.value.code == 4401

    # A token for an identity that never registered.
    ghost_token, _ttl = issue_dev_token(uid="ghost-user", phone_number="+919900000999")
    with pytest.raises(WebSocketDisconnect) as excinfo:
        with client.websocket_connect(_ws_url(ghost_token)) as ws:
            ws.receive_json()
    assert excinfo.value.code == 4401

    # Valid token: connected frame, ping/pong (JSON and plain text), then clean close.
    token, _ttl = issue_dev_token(uid=citizen.uid, phone_number=citizen.phone)
    with client.websocket_connect(_ws_url(token)) as ws:
        hello = ws.receive_json()
        assert hello["type"] == "connected"
        assert hello["account_id"] == citizen.id
        assert hello["server_time"]

        ws.send_json({"type": "ping"})
        pong = ws.receive_json()
        assert pong["type"] == "pong"
        assert pong["server_time"]

        ws.send_text("PING")
        text_pong = ws.receive_json()
        assert text_pong["type"] == "pong"

        # Non-ping chatter and malformed JSON are ignored without dropping the socket.
        ws.send_text("hello there")
        ws.send_text("{not json")
        ws.send_json({"type": "ping"})
        assert ws.receive_json()["type"] == "pong"

    # A suspended account's token is refused on the socket as well.
    suspended = api.post(
        f"/admin/accounts/{volunteer.id}/suspend", admin, json={"reason": "Socket abuse investigation"}
    )
    assert suspended.status_code == 200
    with pytest.raises(WebSocketDisconnect) as excinfo:
        with client.websocket_connect(_ws_url(volunteer.headers["Authorization"].split(" ", 1)[1])) as ws:
            ws.receive_json()
    assert excinfo.value.code == 4401
