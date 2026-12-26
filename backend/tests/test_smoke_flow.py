"""End-to-end happy path: request → offer → assignment → proof → confirmation → points."""

from __future__ import annotations

from tests.conftest import API


def test_full_task_lifecycle(api, admin, citizen, volunteer, client):
    # Volunteer sees the newly created open request in the nearby feed.
    request = api.create_request(citizen)
    request_id = request["id"]
    assert request["status"] == "open"
    assert request["priority_tier"] == "low"

    feed = api.get("/volunteer/requests/nearby", volunteer).json()
    assert feed["total"] == 1
    item = feed["items"][0]
    assert item["id"] == request_id
    assert item["distance_km"] < 0.5

    detail = api.get(f"/volunteer/requests/{request_id}", volunteer)
    assert detail.status_code == 200
    detail = detail.json()
    assert detail["eligibility"]["eligible"] is True
    assert detail["my_offer"] is None

    # Volunteer offers to help.
    offer = api.make_offer(volunteer, request_id)
    assert offer["status"] == "pending"

    refreshed = api.get(f"/requests/{request_id}", citizen).json()
    assert refreshed["status"] == "offers_received"
    assert refreshed["offer_count"] == 1

    offers = api.get(f"/requests/{request_id}/offers", citizen).json()
    assert len(offers) == 1
    assert offers[0]["volunteer"]["first_name"] == "Vikram"
    assert "phone" not in offers[0]["volunteer"]

    # Citizen selects the volunteer.
    selected = api.post(
        f"/requests/{request_id}/select-volunteer", citizen, json={"offer_id": offer["id"]}
    )
    assert selected.status_code == 201, selected.text
    assignment = selected.json()["assignment"]
    assignment_id = assignment["id"]
    assert assignment["status"] == "assigned"

    # Now the volunteer's task shows requester details and exact location.
    task = api.get(f"/volunteer/tasks/{assignment_id}", volunteer).json()
    assert task["requester"]["full_name"] == "Asha Citizen"
    assert task["requester"]["age"] is not None
    assert task["request"]["location"]["latitude"] == 28.6139
    assert task["request"]["location"]["address_line"] is None

    # Start task.
    started = api.start_task(volunteer, assignment_id)
    assert started["status"] == "in_progress"

    # Finishing without a proof is blocked while task_proof_required is on.
    blocked = api.post(f"/volunteer/tasks/{assignment_id}/finish", volunteer, json={"note": "Done"})
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "PROOF_REQUIRED"

    # Upload proof and finish.
    proof = api.add_proof(volunteer, assignment_id)
    assert proof["scan_status"] in ("clean", "unscanned")
    assert proof["url"] and proof["url"].startswith("http://testserver/")
    finished = api.finish_task(volunteer, assignment_id)
    assert finished["status"] == "awaiting_confirmation"

    # Volunteer cannot self-confirm; citizen confirm completes the task and awards points.
    confirm_by_volunteer = api.post(f"/requests/{request_id}/confirm-completion", volunteer)
    assert confirm_by_volunteer.status_code == 403

    confirm = api.post(f"/requests/{request_id}/confirm-completion", citizen)
    assert confirm.status_code == 200, confirm.text
    body = confirm.json()
    assert body["points_awarded"] >= 10
    assert "First Helping Hand" in body["badges_awarded"]
    assert body["request"]["status"] == "completed"

    points = api.get("/volunteer/points", volunteer).json()
    assert points["balance"] >= 10
    assert points["completed_tasks"] == 1
    assert points["recent_transactions"][0]["txn_type"] == "award"

    # Profile now contains the verified volunteer code and rating.
    profile = api.get("/volunteer/profile", volunteer).json()
    assert profile["verified"] is True
    assert profile["volunteer_code"].startswith("HX-V-")
    assert profile["completed_tasks_count"] == 1

    # Duplicate confirmation is rejected (idempotent ledger protects against double-award).
    again = api.post(f"/requests/{request_id}/confirm-completion", citizen)
    assert again.status_code == 409
    events = api.get(f"/requests/{request_id}/events", citizen).json()
    kinds = {e["event_type"] for e in events}
    assert {
        "request.submitted",
        "offer.created",
        "offer.selected",
        "assignment.created",
        "assignment.started",
        "assignment.proof_uploaded",
        "assignment.finished",
        "assignment.completed",
    }.issubset(kinds)

    # Citizen leaves 5-star feedback → bonus points, single bonus only.
    feedback = api.post(
        f"/requests/{request_id}/feedback",
        citizen,
        json={"rating": 5, "comment": "Very helpful and punctual."},
    )
    assert feedback.status_code == 201, feedback.text
    balance_after_feedback = api.get("/volunteer/points", volunteer).json()["balance"]
    assert balance_after_feedback == body["points_awarded"] + 5
    duplicate_feedback = api.post(
        f"/requests/{request_id}/feedback", citizen, json={"rating": 4, "comment": "again"}
    )
    assert duplicate_feedback.status_code == 409

    # Admin dashboard reflects the completed task.
    dashboard = api.get("/admin/dashboard", admin).json()
    assert dashboard["completed_tasks"] == 1
    assert dashboard["total_volunteers"] == 1
    assert dashboard["total_citizens"] == 1
