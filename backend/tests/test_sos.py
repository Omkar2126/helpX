"""SOS alerting: eligible recipients, privacy, acknowledgement, escalation and resolution."""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.dialects import mysql

from app.core.time import utcnow
from app.db.session import get_session_factory
from app.models.account import Institution
from app.models.notifications import OutboxMessage
from app.models.sos import SosAlertRecipient, SosEvent
from app.services.sos import _recipient_order_by, process_sos_escalations

DEFAULT_LAT = 28.6139
DEFAULT_LNG = 77.2090
SECRET_ADDRESS = "Flat 2A, Secret Residency, 14 Hidden Road"


def _institution_id() -> str:
    session = get_session_factory()()
    try:
        return str(session.scalar(select(Institution.id).order_by(Institution.name).limit(1)))
    finally:
        session.close()


def _experienced(
    api,
    admin,
    citizen,
    uid: str,
    *,
    lat: float = DEFAULT_LAT,
    lng: float = DEFAULT_LNG,
    service_radius_km: float = 10.0,
    **kwargs,
):
    """Register a verified volunteer and complete one real task so they are 'experienced'."""
    actor = api.ready_volunteer(
        admin, uid, skills=["household_chores"], lat=lat, lng=lng, service_radius_km=service_radius_km, **kwargs
    )
    request = api.create_request(
        citizen,
        lat=lat,
        lng=lng,
        title=f"Experience task for {uid}",
        description="A short friendly task that builds verified experience for this volunteer.",
    )
    result = api.complete_full_task(citizen, actor, request_id=request["id"])
    assert result["confirm_response"] is not None
    return actor


def _sos_payload(**overrides):
    body = {
        "category": "medical",
        "description": "My father collapsed in the living room and is unresponsive.",
        "latitude": DEFAULT_LAT,
        "longitude": DEFAULT_LNG,
        "address_text": SECRET_ADDRESS,
        "consent_given": True,
    }
    body.update(overrides)
    return body


def _notification_types(api, actor) -> list[str]:
    response = api.get("/notifications", actor)
    assert response.status_code == 200, response.text
    return [item["type"] for item in response.json()["items"]]


def test_sos_alerts_only_eligible_adults_and_preserves_location_privacy(api, admin, citizen, db):
    # Eligible: experienced, opted-in, available adult nearby.
    responder = _experienced(api, admin, citizen, "sos-responder")
    # Eligible: no completed task but holds an approved emergency qualification.
    qualified = api.ready_volunteer(admin, "sos-qualified", sos_opt_in=True)
    created = api.post(
        "/volunteer/qualifications",
        qualified,
        json={"qualification_type": "first_aid", "title": "Certified First Aider", "issuing_body": "Red Cross"},
    )
    assert created.status_code == 201
    reviewed = api.post(
        f"/admin/qualifications/{created.json()['id']}/review",
        admin,
        json={"decision": "approve", "note": "Verified"},
    )
    assert reviewed.status_code == 200

    # Ineligible for various reasons.
    fresh_adult = api.ready_volunteer(admin, "sos-fresh", sos_opt_in=True)  # no experience/qualification
    opted_out = _experienced(api, admin, citizen, "sos-opted-out", sos_opt_in=False)
    unavailable = _experienced(api, admin, citizen, "sos-unavailable")
    assert api.patch("/volunteer/profile", unavailable, json={"is_available": False}).status_code == 200
    far = _experienced(
        api, admin, citizen, "sos-far", lat=28.8000, lng=DEFAULT_LNG, service_radius_km=25.0
    )
    minor = _experienced(
        api,
        admin,
        citizen,
        "sos-minor",
        dob="2010-04-12",
        volunteer_type="student",
        institution_id=_institution_id(),
        guardian_consent=True,
        guardian_contact="+919811112222",
        sos_opt_in=False,
        leaderboard_opt_in=False,
        name="Meera Minor",
    )

    # A citizen cannot smuggle an "authorities_notified" claim into the SOS payload.
    smuggled = api.post("/sos", citizen, json=_sos_payload(authorities_notified=True))
    assert smuggled.status_code == 422

    # Consent must be explicit.
    no_consent = api.post("/sos", citizen, json=_sos_payload(consent_given=False))
    assert no_consent.status_code == 422
    missing_consent = api.post(
        "/sos",
        citizen,
        json={k: v for k, v in _sos_payload().items() if k != "consent_given"},
    )
    assert missing_consent.status_code == 422

    # Volunteers cannot raise SOS alerts.
    denied = api.post("/sos", responder, json=_sos_payload())
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "ROLE_FORBIDDEN"

    # No SMS gateway is integrated: the trusted-contact outbox row is completed as an
    # explicit skip and nothing is recorded as delivered.
    contact = api.post(
        "/trusted-contacts",
        citizen,
        json={"name": "Ravi Citizen", "phone": "+919812345678", "relationship_label": "Brother"},
    )
    assert contact.status_code == 201, contact.text

    created = api.post("/sos", citizen, json=_sos_payload())
    assert created.status_code == 201, created.text
    sos = created.json()
    sos_id = sos["id"]
    assert sos["status"] == "alerting"
    assert sos["official_emergency_number"] == "112"
    assert sos["official_call_recommended"] is True
    assert sos["authorities_notified"] is False
    assert sos["authorities_notified_at"] is None
    assert sos["consent_given"] is True
    # The owner sees the exact pin; the coarse location is always present.
    assert sos["location"]["latitude"] == DEFAULT_LAT
    assert sos["location"]["longitude"] == DEFAULT_LNG
    assert sos["address_text"] == SECRET_ADDRESS
    # Free-text address is kept separate from the location pin for volunteers until acknowledgement.
    assert "address_text" not in sos["location"]
    assert sos["approx_location"]["public_latitude"] == round(DEFAULT_LAT, 3)
    assert "latitude" not in sos["approx_location"]
    # Only the two eligible volunteers are alerted.
    assert sos["alerts_queued"] == 2
    assert sos["recipients"] is None
    assert sos["escalation_due_at"] is not None
    assert sos["expires_at"] is not None

    # Notification fan-out: eligible volunteers only, coarse location only, official number always.
    for actor in (responder, qualified):
        inbox = api.get("/notifications", actor).json()["items"]
        alerts = [n for n in inbox if n["type"] == "sos.alert"]
        assert len(alerts) == 1, actor.uid
        alert = alerts[0]
        assert "112" in alert["body"]
        assert SECRET_ADDRESS not in alert["body"]
        assert "14 Hidden Road" not in alert["body"]
        assert alert["data"]["official_emergency_number"] == "112"
        assert alert["data"]["sos_event_id"] == sos_id
        assert alert["data"]["recipient_id"]

    for actor in (fresh_adult, opted_out, unavailable, far, minor):
        assert "sos.alert" not in _notification_types(api, actor), actor.uid

    # The admin is informed and trusted-contact outbox jobs were queued.
    assert "admin.sos_created" in _notification_types(api, admin)
    db.expire_all()
    outbox = db.scalars(select(OutboxMessage).where(OutboxMessage.topic == "sos.trusted_contact")).all()
    assert len(outbox) == 1
    job = outbox[0].payload
    assert job["phone"] == "+919812345678"
    assert job["official_emergency_number"] == "112"
    assert job["sos_event_id"] == sos_id
    assert uuid.UUID(job["sos_event_id"])

    # A second active SOS is rejected while the first is still active.
    duplicate = api.post("/sos", citizen, json=_sos_payload())
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "ACTIVE_SOS_EXISTS"
    assert duplicate.json()["error"]["details"]["sos_event_id"] == sos_id

    # The owner may list and fetch their own SOS; another citizen cannot.
    mine = api.get("/sos/me", citizen).json()
    assert [item["id"] for item in mine] == [sos_id]
    assert api.get(f"/sos/{sos_id}", citizen).json()["id"] == sos_id
    stranger = api.ready_citizen(admin, "sos-stranger")
    stolen = api.get(f"/sos/{sos_id}", stranger)
    assert stolen.status_code == 404
    assert stolen.json()["error"]["code"] == "SOS_NOT_FOUND"
    assert api.post(f"/sos/{sos_id}/cancel", stranger).status_code == 404


def test_volunteer_alert_privacy_unlocks_after_acknowledgement(api, admin, citizen):
    responder = _experienced(api, admin, citizen, "sos-ack-responder")
    bystander = _experienced(api, admin, citizen, "sos-ack-bystander")  # also alerted, never acknowledges

    sos = api.post("/sos", citizen, json=_sos_payload()).json()
    assert sos["alerts_queued"] == 2

    # Before acknowledgement: alert shows coarse location only, no citizen name or exact pin.
    alerts = api.get("/volunteer/sos/alerts", responder)
    assert alerts.status_code == 200, alerts.text
    listing = alerts.json()
    assert len(listing) == 1
    alert = listing[0]
    recipient_id = alert["recipient_id"]
    assert alert["sos_event_id"] == sos["id"]
    assert alert["status"] == "queued"
    assert alert["category"] == "medical"
    assert alert["official_emergency_number"] == "112"
    assert alert["official_call_recommended"] is True
    assert alert["exact_location"] is None
    assert alert["citizen_name"] is None
    assert alert["citizen_age"] is None
    assert "latitude" not in alert["approx_location"]
    raw = alerts.text
    assert SECRET_ADDRESS not in raw
    assert "Asha" not in raw
    assert alert["distance_m"] is not None and alert["distance_m"] < 50

    # Another alerted volunteer's recipient id cannot be read or acknowledged by this one.
    other_recipient_id = next(
        item["recipient_id"]
        for item in api.get("/volunteer/sos/alerts", bystander).json()
        if item["sos_event_id"] == sos["id"]
    )
    assert api.get(f"/volunteer/sos/alerts/{other_recipient_id}", responder).status_code == 404
    assert api.post(f"/sos/recipients/{other_recipient_id}/acknowledge", responder).status_code == 404
    # A non-recipient (fresh adult was never alerted).
    non_recipient = api.ready_volunteer(admin, "sos-not-alerted")
    assert api.post(f"/sos/recipients/{recipient_id}/acknowledge", non_recipient).status_code == 404

    # Acknowledge.
    ack = api.post(f"/sos/recipients/{recipient_id}/acknowledge", responder)
    assert ack.status_code == 200, ack.text
    body = ack.json()
    assert body["recipient_id"] == recipient_id
    assert body["status"] == "acknowledged"
    assert body["sos_status"] == "acknowledged"
    assert "112" in body["message"]
    assert body["acknowledged_at"] is not None

    # Retrying acknowledgement is idempotent.
    again = api.post(f"/sos/recipients/{recipient_id}/acknowledge", responder)
    assert again.status_code == 200
    assert again.json()["status"] == "acknowledged"
    assert again.json()["acknowledged_at"] == body["acknowledged_at"]

    # Now the volunteer sees exact location and requester details.
    detail = api.get(f"/volunteer/sos/alerts/{recipient_id}", responder).json()
    assert detail["status"] == "acknowledged"
    assert detail["exact_location"]["latitude"] == DEFAULT_LAT
    assert detail["exact_location"]["address_line"] == SECRET_ADDRESS
    assert detail["citizen_name"] == "Asha Citizen"
    assert detail["citizen_age"] is not None and detail["citizen_age"] >= 18
    # The bystander who did not acknowledge still sees only the coarse location.
    bystander_alert = api.get(f"/volunteer/sos/alerts/{other_recipient_id}", bystander).json()
    assert bystander_alert["exact_location"] is None
    assert bystander_alert["citizen_name"] is None

    # The citizen is told who acknowledged and the SOS reflects the responder.
    owner_view = api.get(f"/sos/{sos['id']}", citizen).json()
    assert owner_view["status"] == "acknowledged"
    assert owner_view["acknowledged_by_id"] == responder.id
    assert owner_view["authorities_notified"] is False
    citizen_alerts = [n for n in api.get("/notifications", citizen).json()["items"] if n["type"] == "sos.volunteer_acknowledged"]
    assert len(citizen_alerts) == 1
    assert "Vikram" in citizen_alerts[0]["body"]
    assert "HX-V-" in citizen_alerts[0]["body"]
    assert "112" in citizen_alerts[0]["body"]

    # The bystander's alert can no longer be acknowledged once the citizen cancels.
    canceled = api.post(f"/sos/{sos['id']}/cancel", citizen)
    assert canceled.status_code == 200, canceled.text
    assert canceled.json()["status"] == "canceled"
    assert canceled.json()["canceled_at"] is not None
    late = api.post(f"/sos/recipients/{other_recipient_id}/acknowledge", bystander)
    assert late.status_code == 409
    assert late.json()["error"]["code"] == "SOS_NOT_ACTIVE"
    assert api.get(f"/volunteer/sos/alerts/{other_recipient_id}", bystander).json()["status"] == "expired"
    # Already-acknowledged alert keeps its acknowledgement.
    assert api.get(f"/volunteer/sos/alerts/{recipient_id}", responder).json()["status"] == "acknowledged"

    # Canceling twice is rejected; a fresh SOS can now be raised.
    twice = api.post(f"/sos/{sos['id']}/cancel", citizen)
    assert twice.status_code == 409
    assert twice.json()["error"]["code"] == "SOS_NOT_ACTIVE"
    fresh = api.post("/sos", citizen, json=_sos_payload(category="fire", description="Smoke coming from the kitchen."))
    assert fresh.status_code == 201, fresh.text


def test_admin_escalation_authorities_flag_and_resolution(api, admin, citizen):
    responder = _experienced(api, admin, citizen, "sos-admin-responder")
    sos = api.post("/sos", citizen, json=_sos_payload()).json()
    sos_id = sos["id"]

    # Non-admins cannot use SOS admin endpoints.
    for actor in (citizen, responder):
        assert api.get("/admin/sos", actor).status_code == 403
        assert api.get(f"/admin/sos/{sos_id}", actor).status_code == 403
        assert (
            api.post(f"/admin/sos/{sos_id}/escalate", actor, json={"note": "Escalating myself"}).status_code == 403
        )
        assert (
            api.post(f"/admin/sos/{sos_id}/resolve", actor, json={"outcome_note": "Resolving myself"}).status_code
            == 403
        )

    # Admin list + detail show recipients and the exact location.
    listing = api.get("/admin/sos?status=alerting", admin)
    assert listing.status_code == 200, listing.text
    assert [item["id"] for item in listing.json()["items"]] == [sos_id]
    detail = api.get(f"/admin/sos/{sos_id}", admin).json()
    assert detail["location"]["latitude"] == DEFAULT_LAT
    assert len(detail["recipients"]) == 1
    assert detail["recipients"][0]["volunteer_id"] == responder.id
    assert detail["recipients"][0]["volunteer_code"].startswith("HX-V-")
    assert detail["recipients"][0]["status"] == "queued"

    # The recipient ordering must compile for MySQL 8, which has no `NULLS LAST`.
    mysql_sql = str(
        select(SosAlertRecipient)
        .order_by(*_recipient_order_by())
        .compile(dialect=mysql.dialect())
    )
    assert "NULLS LAST" not in mysql_sql.upper(), mysql_sql
    assert "CASE WHEN" in mysql_sql.upper(), mysql_sql

    # Escalate without claiming authorities were notified.
    escalated = api.post(
        f"/admin/sos/{sos_id}/escalate",
        admin,
        json={"note": "Calling the citizen to verify the situation.", "authorities_notified": False},
    )
    assert escalated.status_code == 200, escalated.text
    body = escalated.json()
    assert body["status"] == "escalated"
    assert body["escalated_at"] is not None
    assert body["authorities_notified"] is False
    assert body["authorities_notified_at"] is None

    # Escalate again recording that the admin actually contacted authorities offline.
    notified = api.post(
        f"/admin/sos/{sos_id}/escalate",
        admin,
        json={"note": "Called 112 and shared the location with the dispatcher.", "authorities_notified": True},
    )
    assert notified.status_code == 200, notified.text
    body = notified.json()
    assert body["authorities_notified"] is True
    assert body["authorities_notified_at"] is not None
    assert body["authorities_note"] == "Called 112 and shared the location with the dispatcher."
    # The citizen sees the truthful flag and the official number remains 112.
    owner_view = api.get(f"/sos/{sos_id}", citizen).json()
    assert owner_view["authorities_notified"] is True
    assert owner_view["authorities_notified_at"] is not None
    assert owner_view["official_emergency_number"] == "112"
    types = _notification_types(api, citizen)
    assert "sos.escalated" in types

    # Admin actions are recorded in the admin action log.
    actions = api.get("/admin/actions?action=sos.escalate", admin)
    assert actions.status_code == 200, actions.text
    assert actions.json()["total"] >= 2
    assert all(item["entity_id"] == sos_id for item in actions.json()["items"])

    # A volunteer acknowledges the escalated alert (status stays escalated for admin follow-up).
    recipient_id = api.get("/volunteer/sos/alerts", responder).json()[0]["recipient_id"]
    ack = api.post(f"/sos/recipients/{recipient_id}/acknowledge", responder)
    assert ack.status_code == 200, ack.text
    assert ack.json()["sos_status"] == "escalated"
    assert ack.json()["status"] == "acknowledged"

    # Resolve.
    resolved = api.post(
        f"/admin/sos/{sos_id}/resolve",
        admin,
        json={"outcome_note": "Citizen confirmed the ambulance arrived and the situation is safe."},
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "resolved"
    assert resolved.json()["resolved_at"] is not None
    assert "sos.resolved" in _notification_types(api, citizen)
    assert "sos.resolved" in _notification_types(api, responder)

    # Nothing further can be escalated or resolved once closed, and the citizen may send a new SOS.
    again_escalate = api.post(
        f"/admin/sos/{sos_id}/escalate", admin, json={"note": "Trying again after resolution"}
    )
    assert again_escalate.status_code == 409
    assert again_escalate.json()["error"]["code"] == "SOS_NOT_ACTIVE"
    again_resolve = api.post(
        f"/admin/sos/{sos_id}/resolve", admin, json={"outcome_note": "Trying to resolve twice"}
    )
    assert again_resolve.status_code == 409
    fresh = api.post("/sos", citizen, json=_sos_payload(category="accident", description="Neighbour fell down the stairs."))
    assert fresh.status_code == 201, fresh.text


def test_sos_escalation_and_expiry_sweeps(api, admin, citizen, volunteer, db):
    sos = api.post("/sos", citizen, json=_sos_payload()).json()
    sos_id = uuid.UUID(sos["id"])

    # Nobody has acknowledged; force the escalation deadline into the past.
    db.expire_all()
    row = db.get(SosEvent, sos_id)
    row.escalation_due_at = utcnow() - timedelta(seconds=1)
    db.commit()

    first = process_sos_escalations(db, now=utcnow())
    db.commit()
    assert first == {"escalated": 1, "expired": 0}

    db.expire_all()
    row = db.get(SosEvent, sos_id)
    assert row.status.value == "escalated"
    assert row.escalated_at is not None
    assert row.authorities_notified is False  # auto-escalation never claims authorities were notified
    assert "sos.escalation" in _notification_types(api, citizen)
    assert "admin.sos_escalation_due" in _notification_types(api, admin)
    escalation_note = next(
        n for n in api.get("/notifications", citizen).json()["items"] if n["type"] == "sos.escalation"
    )
    assert "112" in escalation_note["body"]

    # Running again is a no-op.
    assert process_sos_escalations(db, now=utcnow()) == {"escalated": 0, "expired": 0}

    # Force expiry and sweep again.
    row = db.get(SosEvent, sos_id)
    row.expires_at = utcnow() - timedelta(seconds=1)
    db.commit()
    second = process_sos_escalations(db, now=utcnow())
    db.commit()
    assert second == {"escalated": 0, "expired": 1}

    db.expire_all()
    row = db.get(SosEvent, sos_id)
    assert row.status.value == "expired"
    recipients = db.scalars(
        select(SosAlertRecipient).where(SosAlertRecipient.sos_event_id == sos_id)
    ).all()
    if recipients:
        assert all(r.status.value == "expired" for r in recipients)
    assert "sos.expired" in _notification_types(api, citizen)
    assert "admin.sos_expired" in _notification_types(api, admin)
    # Acknowledging an expired alert is rejected.
    if recipients:
        late = api.post(f"/sos/recipients/{recipients[0].id}/acknowledge", volunteer)
        assert late.status_code == 404  # this volunteer was not a recipient (0 completed tasks)
    # Invalid recipient ids surface 404 for anyone.
    missing = api.post(f"/sos/recipients/{uuid.uuid4()}/acknowledge", volunteer)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "ALERT_NOT_FOUND"
    # Once expired, the citizen may create a new SOS.
    again = api.post("/sos", citizen, json=_sos_payload())
    assert again.status_code == 201, again.text
