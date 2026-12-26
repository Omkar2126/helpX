"""Offers, volunteer selection invariants and the assigned task lifecycle."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select

from app.db.session import get_session_factory
from app.models.account import Account
from app.models.enums import AccountStatus
from app.models.requests import Assignment
from tests.conftest import PNG_BYTES


def _offers(api, citizen, request_id):
    response = api.get(f"/requests/{request_id}/offers", citizen)
    assert response.status_code == 200, response.text
    return response.json()


def test_offer_withdraw_and_reoffer(api, admin, citizen, volunteer):
    request = api.create_request(citizen)
    rid = request["id"]
    offer = api.make_offer(volunteer, rid, "I can help this evening.")
    assert offer["status"] == "pending"

    # Duplicate pending offer is rejected.
    duplicate = api.post(f"/volunteer/requests/{rid}/offers", volunteer, json={"message": "Again"})
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "OFFER_EXISTS"

    # The citizen sees the offer with limited public volunteer details.
    offers = _offers(api, citizen, rid)
    assert len(offers) == 1
    row = offers[0]
    assert row["status"] == "pending"
    assert row["message"] == "I can help this evening."
    assert row["volunteer"]["account_id"] == volunteer.id
    assert row["volunteer"]["first_name"] == "Vikram"
    assert row["volunteer"]["volunteer_code"].startswith("HX-V-")
    assert row["volunteer"]["completed_tasks_count"] == 0
    # Minimal public profile: no phone or exact personal details.
    assert "phone" not in row["volunteer"]

    # The request moved to offers_received.
    assert api.get(f"/requests/{rid}", citizen).json()["status"] == "offers_received"

    # Another volunteer cannot withdraw somebody else's offer.
    other = api.ready_volunteer(admin, "other-offer-vol", skills=["household_chores"])
    stolen = api.delete(f"/volunteer/offers/{offer['id']}", other)
    assert stolen.status_code == 404
    assert stolen.json()["error"]["code"] == "OFFER_NOT_FOUND"

    # The owning volunteer withdraws; the request returns to open when no offers remain.
    withdrawn = api.delete(f"/volunteer/offers/{offer['id']}", volunteer)
    assert withdrawn.status_code == 200, withdrawn.text
    assert withdrawn.json()["status"] == "withdrawn"
    assert withdrawn.json()["responded_at"] is not None
    assert api.get(f"/requests/{rid}", citizen).json()["status"] == "open"

    # Withdrawing twice is rejected.
    again = api.delete(f"/volunteer/offers/{offer['id']}", volunteer)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "OFFER_NOT_PENDING"

    # The same volunteer can offer again after withdrawing.
    reoffer = api.make_offer(volunteer, rid, "Still happy to help.")
    assert reoffer["id"] == offer["id"]
    assert reoffer["status"] == "pending"
    assert reoffer["message"] == "Still happy to help."
    assert api.get(f"/requests/{rid}", citizen).json()["status"] == "offers_received"

    # The old withdrawn status is gone from the owner's list view.
    assert _offers(api, citizen, rid)[0]["status"] == "pending"


def test_select_volunteer_validation_and_rejected_offers(api, admin, citizen, volunteer):
    request = api.create_request(citizen)
    rid = request["id"]

    # Selecting with no offer at all.
    missing = api.post(f"/requests/{rid}/select-volunteer", citizen, json={"offer_id": str(uuid.uuid4())})
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "OFFER_NOT_FOUND"

    first = api.make_offer(volunteer, rid, "I can help.")
    second_vol = api.ready_volunteer(admin, "second-vol", skills=["household_chores"])
    second = api.make_offer(second_vol, rid, "I am also free.")

    # An offer id from a different request cannot be selected here.
    other_request = api.create_request(citizen, title="A different request entirely")
    other_offer = api.make_offer(volunteer, other_request["id"], "For the other request.")
    foreign = api.post(f"/requests/{rid}/select-volunteer", citizen, json={"offer_id": other_offer["id"]})
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "OFFER_NOT_FOUND"

    # Another citizen cannot select on someone else's request.
    intruder = api.ready_citizen(admin, "intruder-cit")
    denied = api.post(f"/requests/{rid}/select-volunteer", intruder, json={"offer_id": first["id"]})
    assert denied.status_code == 404
    assert denied.json()["error"]["code"] == "REQUEST_NOT_FOUND"

    # Withdraw the first offer, then selecting the withdrawn offer is rejected while
    # another offer keeps the request in offers_received.
    api.delete(f"/volunteer/offers/{first['id']}", volunteer).raise_for_status()
    stale = api.post(f"/requests/{rid}/select-volunteer", citizen, json={"offer_id": first["id"]})
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "OFFER_NOT_PENDING"

    # Select the second volunteer successfully.
    selected = api.post(f"/requests/{rid}/select-volunteer", citizen, json={"offer_id": second["id"]})
    assert selected.status_code == 201, selected.text
    body = selected.json()
    assignment = body["assignment"]
    assert assignment["status"] == "assigned"
    assert assignment["volunteer_id"] == second_vol.id
    assert assignment["request_id"] == rid
    assert body["request"]["status"] == "volunteer_confirmed"
    assert body["request"]["active_assignment_id"] == assignment["id"]
    assert body["request"]["active_volunteer"]["account_id"] == second_vol.id
    assert body["request"]["active_volunteer"]["first_name"] == "Vikram"

    # Selecting a second time for the same request is rejected.
    repeat = api.post(f"/requests/{rid}/select-volunteer", citizen, json={"offer_id": second["id"]})
    assert repeat.status_code == 409
    assert repeat.json()["error"]["code"] == "INVALID_STATUS"

    # Exactly one active assignment row exists for the request.
    session = get_session_factory()()
    try:
        count = session.scalar(
            select(func.count(Assignment.id)).where(
                Assignment.request_id == uuid.UUID(rid),
                Assignment.status.in_(["assigned", "in_progress", "awaiting_confirmation", "disputed"]),
            )
        )
    finally:
        session.close()
    assert count == 1

    # The volunteer list now holds the task and the profile shows one active task.
    tasks = api.get("/volunteer/tasks?active=true", second_vol).json()
    assert tasks["total"] == 1
    assert tasks["items"][0]["id"] == assignment["id"]
    profile = api.get("/volunteer/profile", second_vol).json()
    assert profile["active_tasks_count"] == 1

    # The citizen cannot cancel once a volunteer is actively assigned.
    blocked = api.post(f"/requests/{rid}/cancel", citizen)
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "ACTIVE_ASSIGNMENT_EXISTS"


def test_suspend_withdraws_offers_and_selection_rechecks_account(api, admin, citizen, volunteer):
    request = api.create_request(citizen)
    rid = request["id"]
    offer = api.make_offer(volunteer, rid, "I can help.")

    # Suspending the volunteer immediately withdraws their pending offer.
    suspended = api.post(
        f"/admin/accounts/{volunteer.id}/suspend", admin, json={"reason": "Safety review pending"}
    )
    assert suspended.status_code == 200, suspended.text
    row = next(o for o in _offers(api, citizen, rid) if o["id"] == offer["id"])
    assert row["status"] == "withdrawn"
    stale = api.post(f"/requests/{rid}/select-volunteer", citizen, json={"offer_id": offer["id"]})
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "OFFER_NOT_PENDING"
    assert api.get(f"/requests/{rid}", citizen).json()["status"] == "open"

    # Restore, let the volunteer offer again, then simulate an out-of-band suspension
    # (status changed without going through the service) before the citizen selects.
    restored = api.post(
        f"/admin/accounts/{volunteer.id}/restore", admin, json={"reason": "Review cleared"}
    )
    assert restored.status_code == 200, restored.text
    # Suspension revoked old tokens and switched availability off; the volunteer signs
    # in again, marks themselves available and re-offers.
    volunteer.headers = api.headers(volunteer.uid, volunteer.phone)
    available_again = api.patch("/volunteer/profile", volunteer, json={"is_available": True})
    assert available_again.status_code == 200, available_again.text
    assert available_again.json()["sos_opt_in"] is False  # must be re-enabled explicitly
    again = api.make_offer(volunteer, rid, "Back again and ready to help.")

    # Simulate an out-of-band suspension that bypassed the service's offer cleanup.
    session = get_session_factory()()
    try:
        account = session.get(Account, uuid.UUID(volunteer.id))
        account.status = AccountStatus.SUSPENDED
        account.suspended_reason = "Out-of-band hold"
        session.commit()
    finally:
        session.close()

    denied = api.post(f"/requests/{rid}/select-volunteer", citizen, json={"offer_id": again["id"]})
    assert denied.status_code == 409
    assert denied.json()["error"]["code"] == "VOLUNTEER_NOT_ELIGIBLE"


def test_task_lifecycle_errors_proof_gating_and_cancel(api, admin, citizen, volunteer):
    request = api.create_request(citizen)
    rid = request["id"]
    assignment = api.assign(citizen, volunteer, rid)
    aid = assignment["id"]

    # Another volunteer cannot start or cancel a task that is not theirs.
    bystander = api.ready_volunteer(admin, "task-bystander", skills=["household_chores"])
    for path, body in [
        (f"/volunteer/tasks/{aid}/start", None),
        (f"/volunteer/tasks/{aid}/cancel", {"reason": "Trying to cancel someone else's task"}),
    ]:
        response = api.post(path, bystander, json=body) if body else api.post(path, bystander)
        assert response.status_code == 404, (path, response.text)
        assert response.json()["error"]["code"] == "TASK_NOT_FOUND"

    # Cannot finish or upload a proof before starting.
    finish_early = api.post(f"/volunteer/tasks/{aid}/finish", volunteer, json={})
    assert finish_early.status_code == 409
    assert finish_early.json()["error"]["code"] == "INVALID_STATUS"
    proof_early = api.post(
        f"/volunteer/tasks/{aid}/proofs/upload-url",
        volunteer,
        json={"content_type": "image/png", "filename": "p.png", "size_bytes": len(PNG_BYTES)},
    )
    assert proof_early.status_code == 409
    assert proof_early.json()["error"]["code"] == "INVALID_STATUS"

    # Start the task.
    started = api.post(f"/volunteer/tasks/{aid}/start", volunteer)
    assert started.status_code == 200, started.text
    assert started.json()["status"] == "in_progress"
    assert started.json()["started_at"] is not None
    # The task carries the requester's details and exact location now.
    assert started.json()["requester"]["full_name"] == "Asha Citizen"
    assert "latitude" in started.json()["request"]["location"]

    # Starting twice is rejected.
    twice = api.post(f"/volunteer/tasks/{aid}/start", volunteer)
    assert twice.status_code == 409
    assert twice.json()["error"]["code"] == "INVALID_STATUS"

    # Wrong file type for proof is rejected at validation.
    bad_type = api.post(
        f"/volunteer/tasks/{aid}/proofs/upload-url",
        volunteer,
        json={"content_type": "application/pdf", "filename": "proof.pdf", "size_bytes": 1000},
    )
    assert bad_type.status_code == 422
    assert bad_type.json()["error"]["code"] == "VALIDATION_ERROR"

    # Finishing without an acceptable proof is blocked.
    no_proof = api.post(f"/volunteer/tasks/{aid}/finish", volunteer, json={"note": "Done."})
    assert no_proof.status_code == 409
    assert no_proof.json()["error"]["code"] == "PROOF_REQUIRED"

    # A proof ticket whose bytes were never uploaded is not acceptable either.
    ticket = api.post(
        f"/volunteer/tasks/{aid}/proofs/upload-url",
        volunteer,
        json={"content_type": "image/png", "filename": "pending.png", "size_bytes": len(PNG_BYTES)},
    )
    assert ticket.status_code == 201, ticket.text
    pending = api.post(f"/volunteer/tasks/{aid}/finish", volunteer, json={})
    assert pending.status_code == 409
    assert pending.json()["error"]["code"] == "PROOF_REQUIRED"
    incomplete = api.post(
        f"/volunteer/tasks/{aid}/proofs/{ticket.json()['proof_id']}/complete", volunteer
    )
    assert incomplete.status_code == 409
    assert incomplete.json()["error"]["code"] == "UPLOAD_NOT_FOUND"

    # Cancel the in-progress task: the request re-opens for other volunteers.
    canceled = api.post(
        f"/volunteer/tasks/{aid}/cancel", volunteer, json={"reason": "I have a family emergency"}
    )
    assert canceled.status_code == 200, canceled.text
    body = canceled.json()
    assert body["status"] == "canceled"
    assert body["cancel_reason"] == "I have a family emergency"
    assert body["canceled_at"] is not None

    reopened = api.get(f"/requests/{rid}", citizen).json()
    assert reopened["status"] == "open"
    assert reopened["active_assignment_id"] is None
    assert reopened["active_volunteer"] is None

    # The canceled task cannot be started, finished or canceled again.
    for path, payload in [
        ("start", None),
        ("finish", {}),
        ("cancel", {"reason": "Cancelling once more"}),
    ]:
        url = f"/volunteer/tasks/{aid}/{path}"
        response = api.post(url, volunteer, json=payload) if payload is not None else api.post(url, volunteer)
        assert response.status_code == 409, (path, response.text)
        assert response.json()["error"]["code"] == "INVALID_STATUS"

    # The request is genuinely re-openable: a new volunteer can offer and be assigned.
    new_vol = api.ready_volunteer(admin, "new-task-vol", skills=["household_chores"])
    new_assignment = api.assign(citizen, new_vol, rid)
    assert new_assignment["id"] != aid
    assert new_assignment["volunteer_id"] == new_vol.id

    # The citizen now has an active assignment again and sees it in events.
    events = api.get(f"/requests/{rid}/events", citizen).json()
    kinds = [event["event_type"] for event in events]
    assert "assignment.canceled" in kinds
    assert "request.reopened" in kinds
    assert kinds.count("assignment.created") == 2

    # Task listing filters.
    old_tasks = api.get("/volunteer/tasks?active=false", volunteer).json()
    assert [item["id"] for item in old_tasks["items"]] == [aid]
    active_tasks = api.get("/volunteer/tasks?active=true", new_vol).json()
    assert [item["id"] for item in active_tasks["items"]] == [new_assignment["id"]]


def test_full_completion_events_and_requester_details_privacy(api, admin, citizen, volunteer):
    request = api.create_request(citizen)
    rid = request["id"]
    assignment = api.assign(citizen, volunteer, rid)
    aid = assignment["id"]

    # Before starting, the volunteer can already see the requester (selected) but not feedback.
    task = api.get(f"/volunteer/tasks/{aid}", volunteer).json()
    assert task["requester"]["full_name"] == "Asha Citizen"
    assert task["requester"]["age"] is not None
    assert task["feedback"] is None

    api.start_task(volunteer, aid)
    proof = api.add_proof(volunteer, aid, caption="Kitchen cleaned")
    assert proof["scan_status"] in ("clean", "unscanned")
    assert proof["size_bytes"] == len(PNG_BYTES)
    assert proof["caption"] == "Kitchen cleaned"
    assert proof["url"]  # signed download URL for an acceptable proof

    # Pending confirmation blocks a second finish.
    api.finish_task(volunteer, aid, note="All cleaned up.")
    blocked_finish = api.post(f"/volunteer/tasks/{aid}/finish", volunteer, json={"note": "Again"})
    assert blocked_finish.status_code == 409
    assert blocked_finish.json()["error"]["code"] == "INVALID_STATUS"

    # Confirm completion as the citizen.
    confirmed = api.post(f"/requests/{rid}/confirm-completion", citizen)
    assert confirmed.status_code == 200, confirmed.text
    result = confirmed.json()
    assert result["points_awarded"] > 0
    assert result["request"]["status"] == "completed"
    assert "First Helping Hand" in result["badges_awarded"]

    # Events record the whole lifecycle in order.
    events = api.get(f"/requests/{rid}/events", citizen).json()
    kinds = [event["event_type"] for event in events]
    for expected in [
        "request.submitted",
        "offer.created",
        "offer.selected",
        "assignment.created",
        "assignment.started",
        "assignment.proof_uploaded",
        "assignment.finished",
    ]:
        assert expected in kinds, (expected, kinds)
    index = {name: kinds.index(name) for name in kinds}
    assert index["offer.created"] < index["offer.selected"] < index["assignment.started"]
    assert index["assignment.started"] < index["assignment.proof_uploaded"] < index["assignment.finished"]

    # The volunteer's task list now shows the completed task with feedback after submission.
    feedback = api.post(
        f"/requests/{rid}/feedback",
        citizen,
        json={"rating": 5, "comment": "Very helpful and polite.", "safety_issue_flag": False},
    )
    assert feedback.status_code == 201, feedback.text
    finished_task = api.get(f"/volunteer/tasks/{aid}", volunteer).json()
    assert finished_task["status"] == "completed"
    assert finished_task["feedback"]["rating"] == 5
    assert finished_task["duration_minutes"] is not None

    # Events are visible to the volunteer party as well, but not to unrelated accounts.
    assert api.get(f"/requests/{rid}/events", volunteer).status_code == 200
    stranger = api.ready_citizen(admin, "event-stranger")
    assert api.get(f"/requests/{rid}/events", stranger).status_code == 404
