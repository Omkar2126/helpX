"""Help-request lifecycle, ownership, privacy, emergency handling and expiry."""

from __future__ import annotations

from datetime import timedelta

from app.core.time import utcnow
from app.services.requests import expire_due_requests
from tests.conftest import API

EXACT_LAT = 28.613912
EXACT_LNG = 77.209045


def test_request_validation_errors(api, citizen):
    base = {
        "title": "Need some help",
        "description": "Please help me with a small task around the house.",
        "category_slug": "daily_assistance",
        "location": {"latitude": 28.6139, "longitude": 77.209},
    }

    short_desc = api.post("/requests", citizen, json={**base, "description": "too short"})
    assert short_desc.status_code == 422
    assert short_desc.json()["error"]["code"] == "VALIDATION_ERROR"

    bad_category = api.post("/requests", citizen, json={**base, "category_slug": "no_such_category"})
    assert bad_category.status_code == 422
    assert bad_category.json()["error"]["code"] == "INVALID_CATEGORY"

    bad_sub = api.post("/requests", citizen, json={**base, "subcategory": "electrical_repair"})
    assert bad_sub.status_code == 422
    assert bad_sub.json()["error"]["code"] == "INVALID_SUBCATEGORY"

    bad_coords = api.post(
        "/requests", citizen, json={**base, "location": {"latitude": 120, "longitude": 77.2}}
    )
    assert bad_coords.status_code == 422

    scheduled_missing = api.post("/requests", citizen, json={**base, "when_needed": "scheduled"})
    assert scheduled_missing.status_code == 422

    scheduled_past = api.post(
        "/requests",
        citizen,
        json={
            **base,
            "when_needed": "scheduled",
            "scheduled_for": (utcnow() - timedelta(hours=1)).isoformat(),
        },
    )
    assert scheduled_past.status_code == 422
    assert scheduled_past.json()["error"]["code"] == "INVALID_SCHEDULE"

    extra_field = api.post("/requests", citizen, json={**base, "is_emergency": True})
    assert extra_field.status_code == 422
    assert extra_field.json()["error"]["code"] == "VALIDATION_ERROR"


def test_draft_update_submit_and_owner_list(api, citizen, admin):
    draft = api.create_request(
        citizen, submit=False, title="Need kitchen help", description="I need help cleaning my kitchen today."
    )
    assert draft["status"] == "draft"
    rid = draft["id"]
    assert draft["submitted_at"] is None
    assert draft["expires_at"] is None

    # Drafts are not visible to volunteers.
    volunteer = api.ready_volunteer(admin, "draft-vol", skills=["household_chores"])
    assert api.get("/volunteer/requests/nearby", volunteer).json()["total"] == 0

    # Drafts can be edited.
    patched = api.patch(
        f"/requests/{rid}",
        citizen,
        json={"title": "Need kitchen cleaning help", "scheduled_for": None, "when_needed": "immediate"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["title"] == "Need kitchen cleaning help"

    # Invalid updates are rejected.
    bad = api.patch(f"/requests/{rid}", citizen, json={"subcategory": "not_a_subcategory"})
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "INVALID_SUBCATEGORY"
    empty = api.patch(f"/requests/{rid}", citizen, json={})
    assert empty.status_code == 422

    submitted = api.post(f"/requests/{rid}/submit", citizen)
    assert submitted.status_code == 200, submitted.text
    body = submitted.json()
    assert body["status"] == "open"
    assert body["submitted_at"] is not None
    assert body["expires_at"] is not None

    again = api.post(f"/requests/{rid}/submit", citizen)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "INVALID_STATUS"

    # Open requests can still be edited until a volunteer is confirmed.
    edited = api.patch(f"/requests/{rid}", citizen, json={"title": "Changed after submit"})
    assert edited.status_code == 200, edited.text
    assert edited.json()["title"] == "Changed after submit"

    # Now the volunteer sees it in the feed.
    feed = api.get("/volunteer/requests/nearby", volunteer).json()
    assert [i["id"] for i in feed["items"]] == [rid]
    assert feed["items"][0]["title"] == "Changed after submit"

    # Once a volunteer is selected the request is locked for editing.
    api.assign(citizen, volunteer, rid)
    locked = api.patch(f"/requests/{rid}", citizen, json={"title": "Changed after assignment"})
    assert locked.status_code == 409
    assert locked.json()["error"]["code"] == "REQUEST_NOT_EDITABLE"

    # Owner list + status filter.
    mine = api.get("/requests", citizen).json()
    assert mine["total"] == 1
    assert mine["items"][0]["status"] == "volunteer_confirmed"
    assert api.get("/requests?status=volunteer_confirmed", citizen).json()["total"] == 1
    assert api.get("/requests?status=open", citizen).json()["total"] == 0


def test_cancel_rejects_pending_offers_and_blocks_assignment(api, citizen, volunteer):
    request = api.create_request(citizen)
    rid = request["id"]
    offer = api.make_offer(volunteer, rid)

    # Volunteer cannot withdraw after cancellation.
    canceled = api.post(f"/requests/{rid}/cancel", citizen, json={"reason": "I found someone else"})
    assert canceled.status_code == 200, canceled.text
    assert canceled.json()["status"] == "canceled"
    assert canceled.json()["cancel_reason"] == "I found someone else"

    again = api.post(f"/requests/{rid}/cancel", citizen)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "REQUEST_CLOSED"

    select = api.post(f"/requests/{rid}/select-volunteer", citizen, json={"offer_id": offer["id"]})
    assert select.status_code == 409

    # Pending offer was invalidated and the volunteer was notified.
    offers = api.get(f"/requests/{rid}/offers", citizen).json()
    assert offers[0]["status"] == "rejected"

    # The volunteer can no longer create a new offer on a closed request.
    retry = api.post(f"/volunteer/requests/{rid}/offers", volunteer, json={"message": "Still happy to help"})
    assert retry.status_code == 409
    assert retry.json()["error"]["code"] == "REQUEST_NOT_OPEN"


def test_ownership_isolation(api, admin, citizen):
    other = api.ready_citizen(admin, "other-cit", name="Other Citizen")
    request = api.create_request(citizen)
    rid = request["id"]

    # Another citizen gets 404 rather than 403 so request IDs cannot be probed.
    for method, path, kwargs in [
        ("get", f"/requests/{rid}", {}),
        ("patch", f"/requests/{rid}", {"json": {"title": "Hijacked title"}}),
        ("post", f"/requests/{rid}/submit", {}),
        ("post", f"/requests/{rid}/cancel", {}),
        ("get", f"/requests/{rid}/offers", {}),
        ("post", f"/requests/{rid}/confirm-completion", {}),
        ("post", f"/requests/{rid}/feedback", {"json": {"rating": 5}}),
        ("get", f"/requests/{rid}/events", {}),
        ("post", f"/requests/{rid}/dispute", {"json": {"reason": "This is not my request at all"}}),
    ]:
        response = getattr(api, method)(path, other, **kwargs)
        assert response.status_code == 404, (method, path, response.text)
        assert response.json()["error"]["code"] == "REQUEST_NOT_FOUND"

    # The owner still has an untouched open request.
    assert api.get(f"/requests/{rid}", citizen).json()["title"] == "Need help with household chores"


def test_location_privacy_before_and_after_assignment(api, admin, citizen, volunteer):
    body = {
        "title": "Help with shifting a sofa",
        "description": "I need two hands moving a sofa inside my flat this evening.",
        "category_slug": "daily_assistance",
        "subcategory": "household_chores",
        "when_needed": "immediate",
        "location": {
            "latitude": EXACT_LAT,
            "longitude": EXACT_LNG,
            "address_line": "Flat 4B, Rose Apartments, 12 Secret Lane",
            "landmark": "Behind the old post office",
            "area_label": "Connaught Place",
            "city": "New Delhi",
            "state": "Delhi",
        },
        "submit": True,
    }
    response = api.post("/requests", citizen, json=body)
    assert response.status_code == 201, response.text
    request = response.json()
    rid = request["id"]

    # Owner's own detail view contains the exact location.
    loc = request["location"]
    assert loc["latitude"] == EXACT_LAT
    assert loc["longitude"] == EXACT_LNG
    assert loc["address_line"].startswith("Flat 4B")

    # Owner list view exposes only coarse coordinates.
    mine = api.get("/requests", citizen).json()["items"][0]
    assert "latitude" not in mine["location"]
    assert mine["location"]["public_latitude"] == round(EXACT_LAT, 3)
    assert mine["location"]["public_longitude"] == round(EXACT_LNG, 3)

    # Nearby feed: coarse location only, never the address or exact coordinates.
    feed = api.get("/volunteer/requests/nearby", volunteer)
    assert feed.status_code == 200
    raw = feed.text
    assert "Secret Lane" not in raw
    assert "old post office" not in raw
    item = feed.json()["items"][0]
    approx = item["approx_location"]
    assert approx["public_latitude"] == round(EXACT_LAT, 3)
    assert approx["public_longitude"] == round(EXACT_LNG, 3)
    assert "latitude" not in approx and "address_line" not in approx and "landmark" not in approx
    assert "location" not in item

    # Volunteer detail before being selected: still coarse only.
    detail = api.get(f"/volunteer/requests/{rid}", volunteer)
    assert detail.status_code == 200
    assert "Secret Lane" not in detail.text
    assert "latitude" not in detail.json()

    # Admin list view is coarse (list endpoints never leak precise coordinates).
    admin_list = api.get("/admin/requests", admin)
    assert admin_list.status_code == 200, admin_list.text
    assert "Secret Lane" not in admin_list.text
    assert "latitude" not in admin_list.json()["items"][0]["location"]
    # Admin detail view is exact for legitimate moderation.
    admin_detail = api.get(f"/admin/requests/{rid}", admin).json()
    assert admin_detail["location"]["latitude"] == EXACT_LAT
    assert admin_detail["location"]["address_line"].startswith("Flat 4B")

    # After assignment, the selected volunteer sees the exact location and instructions.
    assignment = api.assign(citizen, volunteer, rid)
    task = api.get(f"/volunteer/tasks/{assignment['id']}", volunteer).json()
    task_loc = task["request"]["location"]
    assert task_loc["latitude"] == EXACT_LAT
    assert task_loc["longitude"] == EXACT_LNG
    assert task_loc["address_line"].startswith("Flat 4B")
    assert task_loc["landmark"] == "Behind the old post office"
    # Requester details are revealed only after selection.
    assert task["requester"]["full_name"] == "Asha Citizen"
    assert task["requester"]["age"] >= 18

    # Another (unassigned) volunteer still cannot fetch this task.
    bystander = api.ready_volunteer(admin, "bystander-vol")
    forbidden = api.get(f"/volunteer/tasks/{assignment['id']}", bystander)
    assert forbidden.status_code == 404
    assert forbidden.json()["error"]["code"] == "TASK_NOT_FOUND"


def test_emergency_requests_surface_112_and_require_qualified_volunteers(api, admin, citizen):
    request = api.create_request(
        citizen,
        category_slug="medical_emergency",
        subcategory="breathing_difficulty",
        title="My neighbour is unconscious and not breathing",
        description="My elderly neighbour collapsed and is not breathing properly. Please help now.",
    )
    assert request["priority_tier"] == "high"
    assert request["urgency"] in ("high", "critical")
    assert request["emergency_guidance"]
    assert "112" in request["emergency_guidance"]
    assert "not a substitute" in request["emergency_guidance"]
    rid = request["id"]

    # The citizen receives an advisory notification telling them to call 112.
    inbox = api.get("/notifications", citizen).json()
    advisory = [n for n in inbox["items"] if n["type"] == "request.emergency_advisory"]
    assert advisory and "112" in advisory[0]["body"]

    # A regular adult volunteer without emergency qualifications cannot offer.
    regular = api.ready_volunteer(admin, "regular-vol")
    denied = api.post(f"/volunteer/requests/{rid}/offers", regular, json={"message": "On my way"})
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "NOT_ELIGIBLE"
    reasons = " ".join(denied.json()["error"]["details"]["reasons"]).lower()
    assert "qualification" in reasons

    # The nearby feed still lists it (with priority ordering), but the detail marks the
    # regular volunteer ineligible rather than hiding the safety requirement.
    feed = api.get("/volunteer/requests/nearby", regular).json()
    assert feed["total"] == 1
    assert feed["items"][0]["id"] == rid
    detail = api.get(f"/volunteer/requests/{rid}", regular).json()
    assert detail["eligibility"]["eligible"] is False
    assert any("qualification" in r.lower() for r in detail["eligibility"]["reasons"])
    assert detail["eligibility"]["requirements"]["any_qualifications"]

    # A first-aid qualified volunteer can offer.
    qualified = api.ready_volunteer(admin, "first-aid-vol", skills=["household_chores"])
    qual = api.post(
        "/volunteer/qualifications",
        qualified,
        json={"qualification_type": "first_aid", "title": "Certified First Aider", "issuing_body": "Red Cross"},
    )
    assert qual.status_code == 201, qual.text
    review = api.post(
        f"/admin/qualifications/{qual.json()['id']}/review",
        admin,
        json={"decision": "approve", "note": "Verified"},
    )
    assert review.status_code == 200, review.text

    allowed = api.post(f"/volunteer/requests/{rid}/offers", qualified, json={"message": "I am first-aid certified"})
    assert allowed.status_code == 201, allowed.text

    # Selection re-checks eligibility: if the qualification is revoked, selection fails.
    offer_id = allowed.json()["id"]
    from app.db.session import get_session_factory
    from app.models.volunteer import VolunteerQualification
    import uuid as _uuid

    session = get_session_factory()()
    try:
        row = session.get(VolunteerQualification, _uuid.UUID(qual.json()["id"]))
        row.status = row.status.__class__("rejected")
        session.commit()
    finally:
        session.close()
    selected = api.post(f"/requests/{rid}/select-volunteer", citizen, json={"offer_id": offer_id})
    assert selected.status_code == 409
    assert selected.json()["error"]["code"] == "VOLUNTEER_NOT_ELIGIBLE"


def test_linked_ai_classification_can_raise_priority_but_never_lower_it(api, admin, citizen):
    # AI classification flags high priority for an emergency description.
    classification = api.post(
        "/ai/classify", citizen, json={"text": "My friend has chest pain and cannot breathe."}
    ).json()
    assert classification["priority_tier"] == "high"

    created = api.post(
        "/requests",
        citizen,
        json={
            "title": "Urgent help needed for my friend",
            "description": "My friend has chest pain and cannot breathe. We are near the market.",
            "category_slug": "daily_assistance",
            "subcategory": "household_chores",
            "location": {"latitude": 28.6139, "longitude": 77.209},
            "ai_classification_id": classification["id"],
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["priority_tier"] == "high"
    linked = body["ai_classification"]
    assert linked["id"] == classification["id"]
    assert linked["request_id"] == body["id"]

    # The same classification cannot be linked to a second request.
    duplicate = api.post(
        "/requests",
        citizen,
        json={
            "title": "Second attempt to reuse classification",
            "description": "Trying to reuse the same AI classification for a brand new request.",
            "category_slug": "daily_assistance",
            "location": {"latitude": 28.6139, "longitude": 77.209},
            "ai_classification_id": classification["id"],
        },
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "CLASSIFICATION_IN_USE"

    # Editing the request's category to a low-tier category cannot downgrade the escalated priority.
    patched = api.patch(
        f"/requests/{body['id']}",
        citizen,
        json={"category_slug": "grocery_household", "subcategory": "grocery_pickup"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["priority_tier"] == "high"

    # Somebody else's classification id is rejected.
    other = api.ready_citizen(admin, "ai-other")
    foreign = api.post(
        "/requests",
        other,
        json={
            "title": "Request with someone else's classification",
            "description": "This should not be allowed because the classification belongs to another user.",
            "category_slug": "daily_assistance",
            "location": {"latitude": 28.6139, "longitude": 77.209},
            "ai_classification_id": classification["id"],
        },
    )
    assert foreign.status_code == 422
    assert foreign.json()["error"]["code"] == "INVALID_CLASSIFICATION"


def test_expiry_sweep_expires_stale_requests_and_offers(api, citizen, volunteer, db):
    request = api.create_request(citizen)
    offer = api.make_offer(volunteer, request["id"])

    from app.models.requests import HelpRequest, RequestOffer
    import uuid as _uuid

    row = db.get(HelpRequest, _uuid.UUID(request["id"]))
    row.expires_at = utcnow() - timedelta(minutes=5)
    db.commit()

    count = expire_due_requests(db)
    db.commit()
    assert count == 1

    db.expire_all()
    assert db.get(HelpRequest, _uuid.UUID(request["id"])).status.value == "expired"
    assert db.get(RequestOffer, _uuid.UUID(offer["id"])).status.value == "expired"

    # Further sweeps are no-ops.
    assert expire_due_requests(db) == 0

    # The volunteer's offer endpoint reports the request as expired/closed.
    response = api.post(f"/volunteer/requests/{request['id']}/offers", volunteer, json={"message": "Hi"})
    assert response.status_code == 409
    admin_notifications = api.get("/notifications", citizen).json()
    assert any(n["type"] == "request.expired" for n in admin_notifications["items"])
