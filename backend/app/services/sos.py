"""SOS alerting: eligible adult volunteers, acknowledgement, escalation and resolution.

Safety rules enforced here:
- Only approved, available, opted-in ADULT volunteers who are experienced
  (completed tasks or emergency qualifications) and nearby ever receive an alert.
- The official emergency number is always surfaced and is never replaced by HelpX.
- ``authorities_notified`` can only be changed by an administrator recording an
  offline contact; HelpX never claims to dispatch authorities or volunteers.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.core.time import age_years, utcnow
from app.models.account import Account, TrustedContact
from app.models.enums import (
    SOS_ACTIVE_STATUSES,
    AccountRole,
    AlertRecipientStatus,
    SosCategory,
    SosStatus,
)
from app.models.notifications import Notification
from app.models.sos import SosAlertRecipient, SosEvent
from app.schemas.sos import (
    SosAdminEscalateRequest,
    SosAdminResolveRequest,
    SosCreateRequest,
    SosRead,
    SosRecipientAdminRead,
    SosVolunteerAlertRead,
)
from app.services.audit import record_admin_action, record_audit
from app.services.geo import haversine_km, round_public
from app.services.matching import find_sos_recipients
from app.services.notifications import create_notification, enqueue_outbox, notify_admins
from app.services.settings import get_setting

logger = logging.getLogger(__name__)

_CATEGORY_LABELS: dict[SosCategory, str] = {
    SosCategory.MEDICAL: "Medical emergency",
    SosCategory.PERSONAL_SAFETY: "Personal safety emergency",
    SosCategory.FIRE: "Fire emergency",
    SosCategory.ACCIDENT: "Accident",
    SosCategory.OTHER: "Emergency",
}


def _official_number(db: Session) -> str:
    return str(get_setting(db, "default_official_emergency_number"))


def _lock_sos(db: Session, sos_id: uuid.UUID) -> SosEvent:
    db.execute(select(SosEvent.id).where(SosEvent.id == sos_id).with_for_update())
    sos = db.get(SosEvent, sos_id)
    if sos is None:
        raise NotFoundError("SOS event not found.", code="SOS_NOT_FOUND")
    return sos


def _recipient_order_by() -> tuple:
    """Order recipients by distance with NULLs last, portably.

    MySQL 8 rejects the ``NULLS LAST`` syntax SQLAlchemy emits for
    ``.nulls_last()``, so express it as ``CASE WHEN distance_m IS NULL``.
    """
    return (
        case((SosAlertRecipient.distance_m.is_(None), 1), else_=0),
        SosAlertRecipient.distance_m.asc(),
    )


def _alert_count(db: Session, sos_id: uuid.UUID) -> int:
    return int(
        db.scalar(select(func.count(SosAlertRecipient.id)).where(SosAlertRecipient.sos_event_id == sos_id)) or 0
    )


def _recipient_read(db: Session, recipient: SosAlertRecipient) -> SosRecipientAdminRead:
    volunteer = recipient.volunteer or db.get(Account, recipient.volunteer_id)
    profile = None
    if volunteer is not None:
        from app.models.volunteer import VolunteerProfile

        profile = db.get(VolunteerProfile, volunteer.id)
    return SosRecipientAdminRead(
        recipient_id=recipient.id,
        volunteer_id=recipient.volunteer_id,
        volunteer_name=volunteer.full_name if volunteer is not None else None,
        volunteer_code=profile.volunteer_code if profile is not None else None,
        distance_m=recipient.distance_m,
        status=recipient.status,
        attempts=recipient.attempts,
        last_error=recipient.last_error,
        sent_at=recipient.sent_at,
        acknowledged_at=recipient.acknowledged_at,
    )


def sos_to_read(
    db: Session,
    sos: SosEvent,
    *,
    for_owner: bool = False,
    include_recipients: bool = False,
) -> SosRead:
    from app.schemas.common import ApproxLocationRead, ExactLocationRead

    approx = ApproxLocationRead(
        public_latitude=sos.public_latitude,
        public_longitude=sos.public_longitude,
    )
    exact = None
    if for_owner or include_recipients:
        exact = ExactLocationRead(
            public_latitude=sos.public_latitude,
            public_longitude=sos.public_longitude,
            latitude=sos.latitude,
            longitude=sos.longitude,
        )
    recipients = None
    if include_recipients:
        rows = db.scalars(
            select(SosAlertRecipient)
            .where(SosAlertRecipient.sos_event_id == sos.id)
            .order_by(*_recipient_order_by())
        ).all()
        recipients = [_recipient_read(db, row) for row in rows]
    return SosRead(
        id=sos.id,
        citizen_id=sos.citizen_id,
        category=sos.category,
        description=sos.description,
        status=sos.status,
        consent_given=sos.consent_given,
        approx_location=approx,
        location=exact,
        address_text=sos.address_text,
        official_emergency_number=sos.official_emergency_number,
        official_call_recommended=True,
        authorities_notified=sos.authorities_notified,
        authorities_notified_at=sos.authorities_notified_at,
        authorities_note=sos.authorities_note,
        escalation_due_at=sos.escalation_due_at,
        escalated_at=sos.escalated_at,
        acknowledged_by_id=sos.acknowledged_by_id,
        acknowledged_at=sos.acknowledged_at,
        resolved_at=sos.resolved_at,
        canceled_at=sos.canceled_at,
        expires_at=sos.expires_at,
        created_at=sos.created_at,
        updated_at=sos.updated_at,
        alerts_queued=_alert_count(db, sos.id),
        recipients=recipients,
    )


# ── Citizen-facing ──────────────────────────────────────────────
def create_sos(db: Session, account: Account, payload: SosCreateRequest) -> SosEvent:
    if account.role != AccountRole.CITIZEN:
        raise ForbiddenError("Only citizen accounts can send SOS alerts.", code="ROLE_FORBIDDEN")
    existing = db.scalar(
        select(SosEvent).where(
            SosEvent.citizen_id == account.id, SosEvent.status.in_(SOS_ACTIVE_STATUSES)
        )
    )
    if existing is not None:
        raise ConflictError(
            "You already have an active SOS alert. Cancel or resolve it before sending another.",
            code="ACTIVE_SOS_EXISTS",
            details={"sos_event_id": str(existing.id)},
        )

    now = utcnow()
    official = _official_number(db)
    radius_km = float(get_setting(db, "sos_radius_km"))
    expiry_minutes = int(get_setting(db, "sos_expiry_minutes"))
    ack_timeout = int(get_setting(db, "sos_ack_timeout_seconds"))
    public_lat, public_lng = round_public(payload.latitude, payload.longitude)

    sos = SosEvent(
        citizen_id=account.id,
        category=payload.category,
        description=(payload.description or "").strip()[:500] or None,
        latitude=payload.latitude,
        longitude=payload.longitude,
        public_latitude=public_lat,
        public_longitude=public_lng,
        address_text=(payload.address_text or "").strip()[:300] or None,
        consent_given=True,
        status=SosStatus.ALERTING,
        official_emergency_number=official,
        authorities_notified=False,
        escalation_due_at=now + timedelta(seconds=ack_timeout),
        expires_at=now + timedelta(minutes=expiry_minutes),
    )
    db.add(sos)
    db.flush()

    ranked = find_sos_recipients(
        db, latitude=payload.latitude, longitude=payload.longitude, radius_km=radius_km, now=now
    )
    category_label = _CATEGORY_LABELS.get(payload.category, "Emergency")
    area = sos.address_text or "your area"
    queued = 0
    for candidate in ranked:
        recipient = SosAlertRecipient(
            sos_event_id=sos.id,
            volunteer_id=candidate.account_id,
            distance_m=round(candidate.distance_km * 1000.0, 1),
            status=AlertRecipientStatus.QUEUED,
        )
        db.add(recipient)
        db.flush()
        notification = create_notification(
            db,
            candidate.account_id,
            "sos.alert",
            f"SOS — {category_label} nearby",
            f"A citizen needs urgent help near {public_lat}, {public_lng}. "
            f"Open HelpX for details (exact location unlocks when you acknowledge). "
            f"Always call {official} if you are on scene or need emergency services.",
            data={
                "sos_event_id": str(sos.id),
                "recipient_id": str(recipient.id),
                "category": payload.category.value,
                "official_emergency_number": official,
            },
            push=True,
        )
        if notification is not None:
            recipient.notification_id = notification.id
            queued += 1
    # Notify trusted contacts through the outbox (no SMS gateway is integrated;
    # the worker logs the hand-off and completes the row without claiming delivery).
    contacts = db.scalars(
        select(TrustedContact).where(
            TrustedContact.account_id == account.id, TrustedContact.notify_on_sos.is_(True)
        )
    ).all()
    for contact in contacts:
        enqueue_outbox(
            db,
            "sos.trusted_contact",
            {
                "sos_event_id": str(sos.id),
                "contact_name": contact.name,
                "phone": contact.phone,
                "recipient_name": account.full_name,
                "category": payload.category.value,
                "official_emergency_number": official,
            },
        )

    notify_admins(
        db,
        "admin.sos_created",
        "SOS alert raised",
        f"{account.full_name} raised a {category_label.lower()} SOS near {area}. "
        f"{queued} eligible volunteer(s) alerted. Official number: {official}.",
        data={"sos_event_id": str(sos.id), "category": payload.category.value, "alerts_queued": queued},
    )
    record_audit(
        db,
        "sos.created",
        actor=account,
        entity_type="sos_event",
        entity_id=sos.id,
        details={"category": payload.category.value, "alerts_queued": queued, "consent_given": True},
    )
    enqueue_outbox(
        db,
        "realtime.event",
        {
            "account_ids": [str(account.id)],
            "event": "sos.created",
            "data": {"sos_event_id": str(sos.id), "alerts_queued": queued},
        },
    )
    return sos


def get_sos_for_owner(db: Session, account: Account, sos_id: uuid.UUID) -> SosEvent:
    sos = db.get(SosEvent, sos_id)
    if sos is None or sos.citizen_id != account.id:
        raise NotFoundError("SOS event not found.", code="SOS_NOT_FOUND")
    return sos


def list_my_sos(db: Session, account: Account, limit: int = 20) -> list[SosEvent]:
    return list(
        db.scalars(
            select(SosEvent)
            .where(SosEvent.citizen_id == account.id)
            .order_by(SosEvent.created_at.desc())
            .limit(limit)
        ).all()
    )


def cancel_sos(db: Session, account: Account, sos_id: uuid.UUID) -> SosEvent:
    sos = _lock_sos(db, sos_id)
    if sos.citizen_id != account.id:
        raise NotFoundError("SOS event not found.", code="SOS_NOT_FOUND")
    if sos.status not in SOS_ACTIVE_STATUSES:
        raise ConflictError("This SOS alert is no longer active.", code="SOS_NOT_ACTIVE")
    now = utcnow()
    sos.status = SosStatus.CANCELED
    sos.canceled_at = now
    recipients = db.scalars(
        select(SosAlertRecipient).where(SosAlertRecipient.sos_event_id == sos.id)
    ).all()
    for recipient in recipients:
        if recipient.status in (
            AlertRecipientStatus.QUEUED,
            AlertRecipientStatus.SENT,
            AlertRecipientStatus.FAILED,
            AlertRecipientStatus.INVALID_TOKEN,
        ):
            recipient.status = AlertRecipientStatus.EXPIRED
            create_notification(
                db,
                recipient.volunteer_id,
                "sos.canceled",
                "SOS canceled",
                "The citizen canceled the SOS alert near you. No action is needed.",
                data={"sos_event_id": str(sos.id)},
            )
    notify_admins(
        db,
        "admin.sos_canceled",
        "SOS canceled by citizen",
        f"{account.full_name} canceled their SOS alert.",
        data={"sos_event_id": str(sos.id)},
    )
    record_audit(db, "sos.canceled", actor=account, entity_type="sos_event", entity_id=sos.id)
    db.flush()
    return sos


# ── Volunteer-facing ────────────────────────────────────────────
def acknowledge_alert(db: Session, account: Account, recipient_id: uuid.UUID) -> tuple[SosAlertRecipient, SosEvent]:
    recipient = db.get(SosAlertRecipient, recipient_id)
    if recipient is None or recipient.volunteer_id != account.id:
        raise NotFoundError("SOS alert not found.", code="ALERT_NOT_FOUND")
    sos = _lock_sos(db, recipient.sos_event_id)
    db.refresh(recipient)
    if recipient.status == AlertRecipientStatus.ACKNOWLEDGED:
        return recipient, sos
    if sos.status not in SOS_ACTIVE_STATUSES:
        raise ConflictError("This SOS alert is no longer active.", code="SOS_NOT_ACTIVE")
    now = utcnow()
    if sos.expires_at is not None and sos.expires_at <= now:
        raise ConflictError("This SOS alert has expired.", code="SOS_EXPIRED")

    recipient.status = AlertRecipientStatus.ACKNOWLEDGED
    recipient.acknowledged_at = now
    if sos.status == SosStatus.ALERTING:
        sos.status = SosStatus.ACKNOWLEDGED
        sos.acknowledged_by_id = account.id
        sos.acknowledged_at = now
    db.flush()

    official = sos.official_emergency_number
    parts = account.full_name.strip().split()
    first_name = parts[0] if parts else "A volunteer"
    from app.models.volunteer import VolunteerProfile

    profile = db.get(VolunteerProfile, account.id)
    code_text = f" (Volunteer ID {profile.volunteer_code})" if profile is not None and profile.volunteer_code else ""
    distance_text = (
        f" They are about {max(0.05, recipient.distance_m / 1000.0):.1f} km away."
        if recipient.distance_m is not None
        else ""
    )
    create_notification(
        db,
        sos.citizen_id,
        "sos.volunteer_acknowledged",
        "A volunteer is responding",
        f"{first_name}{code_text} acknowledged your SOS and is on the way.{distance_text} "
        f"Keep your phone nearby. If you are in immediate danger, call {official}.",
        data={
            "sos_event_id": str(sos.id),
            "recipient_id": str(recipient.id),
            "volunteer_id": str(account.id),
        },
    )
    notify_admins(
        db,
        "admin.sos_acknowledged",
        "SOS acknowledged by volunteer",
        f"{account.full_name} acknowledged the SOS from {sos.citizen.full_name if sos.citizen else 'a citizen'}.",
        data={"sos_event_id": str(sos.id), "volunteer_id": str(account.id)},
    )
    record_audit(
        db,
        "sos.acknowledged",
        actor=account,
        entity_type="sos_event",
        entity_id=sos.id,
        details={"recipient_id": str(recipient.id), "distance_m": recipient.distance_m},
    )
    enqueue_outbox(
        db,
        "realtime.event",
        {
            "account_ids": [str(sos.citizen_id)],
            "event": "sos.acknowledged",
            "data": {"sos_event_id": str(sos.id), "recipient_id": str(recipient.id)},
        },
    )
    return recipient, sos


def list_volunteer_alerts(
    db: Session, account: Account, *, limit: int = 50
) -> list[tuple[SosAlertRecipient, SosEvent]]:
    recipients = db.scalars(
        select(SosAlertRecipient)
        .where(SosAlertRecipient.volunteer_id == account.id)
        .order_by(SosAlertRecipient.created_at.desc())
        .limit(limit)
    ).all()
    result: list[tuple[SosAlertRecipient, SosEvent]] = []
    for recipient in recipients:
        sos = db.get(SosEvent, recipient.sos_event_id)
        if sos is not None:
            result.append((recipient, sos))
    result.sort(key=lambda pair: (0 if pair[1].status in SOS_ACTIVE_STATUSES else 1, -pair[1].created_at.timestamp()))
    return result


def get_volunteer_alert(db: Session, account: Account, recipient_id: uuid.UUID) -> tuple[SosAlertRecipient, SosEvent]:
    recipient = db.get(SosAlertRecipient, recipient_id)
    if recipient is None or recipient.volunteer_id != account.id:
        raise NotFoundError("SOS alert not found.", code="ALERT_NOT_FOUND")
    sos = db.get(SosEvent, recipient.sos_event_id)
    if sos is None:
        raise NotFoundError("SOS event not found.", code="SOS_NOT_FOUND")
    return recipient, sos


def volunteer_alert_read(db: Session, recipient: SosAlertRecipient, sos: SosEvent) -> SosVolunteerAlertRead:
    from app.models.account import CitizenProfile
    from app.schemas.common import ApproxLocationRead, ExactLocationRead

    approx = ApproxLocationRead(
        public_latitude=sos.public_latitude, public_longitude=sos.public_longitude
    )
    # Exact location and requester details unlock only after the volunteer acknowledges.
    acknowledged = recipient.status == AlertRecipientStatus.ACKNOWLEDGED
    exact = None
    citizen_name = None
    citizen_age = None
    if acknowledged:
        exact = ExactLocationRead(
            public_latitude=sos.public_latitude,
            public_longitude=sos.public_longitude,
            latitude=sos.latitude,
            longitude=sos.longitude,
            address_line=sos.address_text,
        )
        citizen = sos.citizen or db.get(Account, sos.citizen_id)
        if citizen is not None:
            citizen_name = citizen.full_name
            profile = db.get(CitizenProfile, citizen.id)
            if profile is not None and profile.date_of_birth is not None:
                citizen_age = age_years(profile.date_of_birth)
    return SosVolunteerAlertRead(
        recipient_id=recipient.id,
        sos_event_id=sos.id,
        category=sos.category,
        description=sos.description,
        status=recipient.status,
        distance_m=recipient.distance_m,
        approx_location=approx,
        exact_location=exact,
        citizen_name=citizen_name,
        citizen_age=citizen_age,
        official_emergency_number=sos.official_emergency_number,
        official_call_recommended=True,
        created_at=sos.created_at,
        acknowledged_at=recipient.acknowledged_at,
        sent_at=recipient.sent_at,
    )


# ── Admin ───────────────────────────────────────────────────────
def admin_list_sos(
    db: Session,
    *,
    status: SosStatus | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[SosEvent], int]:
    conditions = []
    if status is not None:
        conditions.append(SosEvent.status == status)
    base = select(SosEvent).where(*conditions)
    total = int(db.scalar(select(func.count()).select_from(base.subquery())) or 0)
    items = db.scalars(
        base.order_by(SosEvent.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return list(items), total


def admin_escalate_sos(
    db: Session, admin: Account, sos_id: uuid.UUID, payload: SosAdminEscalateRequest
) -> SosEvent:
    if admin.role != AccountRole.ADMIN:
        raise ForbiddenError("Admin access only.", code="ROLE_FORBIDDEN")
    sos = _lock_sos(db, sos_id)
    if sos.status not in SOS_ACTIVE_STATUSES:
        raise ConflictError("Only active SOS alerts can be escalated.", code="SOS_NOT_ACTIVE")
    now = utcnow()
    note = payload.note.strip()[:300]
    if sos.status in (SosStatus.ALERTING, SosStatus.ACKNOWLEDGED):
        sos.status = SosStatus.ESCALATED
    if sos.escalated_at is None:
        sos.escalated_at = now
    if payload.authorities_notified:
        if not sos.authorities_notified:
            sos.authorities_notified = True
            sos.authorities_notified_at = now
        sos.authorities_note = note
    db.flush()
    create_notification(
        db,
        sos.citizen_id,
        "sos.escalated",
        "SOS escalated",
        f"HelpX support has escalated your SOS. Note: {note}. "
        f"If you are in immediate danger, call {sos.official_emergency_number} now.",
        data={
            "sos_event_id": str(sos.id),
            "authorities_notified": sos.authorities_notified,
            "official_emergency_number": sos.official_emergency_number,
        },
    )
    record_admin_action(
        db,
        admin,
        "sos.escalate",
        "sos_event",
        sos.id,
        reason=note,
        details={"authorities_notified": payload.authorities_notified},
    )
    return sos


def admin_resolve_sos(
    db: Session, admin: Account, sos_id: uuid.UUID, payload: SosAdminResolveRequest
) -> SosEvent:
    if admin.role != AccountRole.ADMIN:
        raise ForbiddenError("Admin access only.", code="ROLE_FORBIDDEN")
    sos = _lock_sos(db, sos_id)
    if sos.status not in SOS_ACTIVE_STATUSES:
        raise ConflictError("Only active SOS alerts can be resolved.", code="SOS_NOT_ACTIVE")
    now = utcnow()
    note = payload.outcome_note.strip()[:500]
    sos.status = SosStatus.RESOLVED
    sos.resolved_at = now
    recipients = db.scalars(
        select(SosAlertRecipient).where(SosAlertRecipient.sos_event_id == sos.id)
    ).all()
    for recipient in recipients:
        if recipient.status == AlertRecipientStatus.ACKNOWLEDGED:
            create_notification(
                db,
                recipient.volunteer_id,
                "sos.resolved",
                "SOS resolved",
                "The SOS alert you responded to has been resolved. Thank you for helping.",
                data={"sos_event_id": str(sos.id)},
            )
    create_notification(
        db,
        sos.citizen_id,
        "sos.resolved",
        "SOS resolved",
        f"HelpX support has marked your SOS as resolved. Note: {note}",
        data={"sos_event_id": str(sos.id)},
    )
    record_admin_action(
        db, admin, "sos.resolve", "sos_event", sos.id, reason=note, details={}
    )
    db.flush()
    return sos


# ── Background processing ───────────────────────────────────────
def process_sos_escalations(db: Session, now: datetime | None = None) -> dict[str, int]:
    """Escalate unacknowledged SOS alerts past their deadline and expire stale ones."""
    now = now or utcnow()
    escalated = 0
    expired = 0

    due = db.scalars(
        select(SosEvent).where(
            SosEvent.status == SosStatus.ALERTING,
            SosEvent.escalated_at.is_(None),
            SosEvent.escalation_due_at.is_not(None),
            SosEvent.escalation_due_at <= now,
        )
    ).all()
    for sos in due:
        sos.status = SosStatus.ESCALATED
        sos.escalated_at = now
        escalated += 1
        create_notification(
            db,
            sos.citizen_id,
            "sos.escalation",
            "SOS escalated — call emergency services",
            f"No volunteer has acknowledged your SOS yet, so HelpX has escalated it to our support team. "
            f"If you are in danger, call {sos.official_emergency_number} immediately.",
            data={"sos_event_id": str(sos.id), "official_emergency_number": sos.official_emergency_number},
        )
        notify_admins(
            db,
            "admin.sos_escalation_due",
            "SOS needs attention",
            f"An SOS alert has not been acknowledged within the response window and was auto-escalated. "
            f"Official number shown to the citizen: {sos.official_emergency_number}.",
            data={"sos_event_id": str(sos.id)},
        )
        record_audit(
            db, "sos.auto_escalated", actor_role="system", entity_type="sos_event", entity_id=sos.id
        )

    stale = db.scalars(
        select(SosEvent).where(
            SosEvent.status.in_(SOS_ACTIVE_STATUSES),
            SosEvent.expires_at.is_not(None),
            SosEvent.expires_at <= now,
        )
    ).all()
    for sos in stale:
        sos.status = SosStatus.EXPIRED
        recipients = db.scalars(
            select(SosAlertRecipient).where(SosAlertRecipient.sos_event_id == sos.id)
        ).all()
        for recipient in recipients:
            if recipient.status in (
                AlertRecipientStatus.QUEUED,
                AlertRecipientStatus.SENT,
                AlertRecipientStatus.FAILED,
                AlertRecipientStatus.INVALID_TOKEN,
            ):
                recipient.status = AlertRecipientStatus.EXPIRED
        expired += 1
        create_notification(
            db,
            sos.citizen_id,
            "sos.expired",
            "SOS alert expired",
            f"Your SOS alert expired automatically. If you still need help, call {sos.official_emergency_number} "
            "or send a new SOS.",
            data={"sos_event_id": str(sos.id)},
        )
        notify_admins(
            db,
            "admin.sos_expired",
            "SOS expired",
            "An active SOS alert reached its expiry time and was closed automatically.",
            data={"sos_event_id": str(sos.id)},
        )
        record_audit(db, "sos.expired", actor_role="system", entity_type="sos_event", entity_id=sos.id)
    if escalated or expired:
        db.flush()
    return {"escalated": escalated, "expired": expired}
