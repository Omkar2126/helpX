"""Safety reports, trusted contacts, disputes and the admin console."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.db.session import get_session_factory
from app.models.account import Institution
from tests.conftest import API


def _institution_id() -> str:
    session = get_session_factory()()
    try:
        return str(session.scalar(select(Institution.id).order_by(Institution.name).limit(1)))
    finally:
        session.close()


def _finished_not_confirmed(api, citizen, volunteer, **request_kwargs):
    """Complete a task and mark it finished, leaving it awaiting confirmation."""
    request = api.create_request(citizen, **request_kwargs)
    assignment = api.assign(citizen, volunteer, request["id"])
    api.start_task(volunteer, assignment["id"])
    api.add_proof(volunteer, assignment["id"])
    api.finish_task(volunteer, assignment["id"])
    return request, assignment


def _notification_types(api, actor) -> list[str]:
    return [item["type"] for item in api.get("/notifications", actor).json()["items"]]


# ── Safety reports ──────────────────────────────────────────────
def test_safety_report_create_list_and_admin_resolution(api, admin, citizen, volunteer):
    # Description must be meaningful.
    short = api.post(
        "/safety/reports",
        citizen,
        json={"reported_account_id": volunteer.id, "category": "harassment", "description": "too short"},
    )
    assert short.status_code == 422
    assert short.json()["error"]["code"] == "VALIDATION_ERROR"

    # Cannot report yourself.
    myself = api.post(
        "/safety/reports",
        citizen,
        json={
            "reported_account_id": citizen.id,
            "category": "other",
            "description": "Reporting myself by mistake while testing.",
        },
    )
    assert myself.status_code == 409
    assert myself.json()["error"]["code"] == "SELF_REPORT"

    # Unknown reported account.
    ghost = api.post(
        "/safety/reports",
        citizen,
        json={
            "reported_account_id": str(uuid.uuid4()),
            "category": "other",
            "description": "This account does not exist anywhere.",
        },
    )
    assert ghost.status_code == 404
    assert ghost.json()["error"]["code"] == "ACCOUNT_NOT_FOUND"

    created = api.post(
        "/safety/reports",
        citizen,
        json={
            "reported_account_id": volunteer.id,
            "category": "harassment",
            "description": "The volunteer repeatedly called after I asked them to stop.",
            "severity": "high",
        },
    )
    assert created.status_code == 201, created.text
    report = created.json()
    assert report["status"] == "open"
    assert report["severity"] == "high"
    assert report["category"] == "harassment"
    assert report["reporter_id"] == citizen.id
    assert report["reported_account_id"] == volunteer.id
    assert report["resolved_at"] is None

    mine = api.get("/safety/reports/me", citizen).json()
    assert [r["id"] for r in mine] == [report["id"]]
    assert api.get("/safety/reports/me", volunteer).json() == []

    # Admins were notified of the new report.
    assert "admin.safety_report" in _notification_types(api, admin)

    # Only admins may list or resolve reports.
    for actor in (citizen, volunteer):
        assert api.get("/admin/safety-reports", actor).status_code == 403
        assert (
            api.post(
                f"/admin/safety-reports/{report['id']}/resolve",
                actor,
                json={"status": "dismissed", "resolution_note": "Not an admin"},
            ).status_code
            == 403
        )

    listing = api.get("/admin/safety-reports?status=open&severity=high", admin).json()
    assert listing["total"] == 1
    assert listing["items"][0]["id"] == report["id"]
    assert api.get("/admin/safety-reports?status=resolved", admin).json()["total"] == 0

    # Invalid statuses are rejected by validation.
    bad_status = api.post(
        f"/admin/safety-reports/{report['id']}/resolve",
        admin,
        json={"status": "ignored", "resolution_note": "Trying an unknown state"},
    )
    assert bad_status.status_code == 422

    # Dismissing the first report notifies the reporter.
    dismissed = api.post(
        f"/admin/safety-reports/{report['id']}/resolve",
        admin,
        json={"status": "dismissed", "resolution_note": "Reviewed call logs; no policy breach found."},
    )
    assert dismissed.status_code == 200, dismissed.text
    body = dismissed.json()
    assert body["status"] == "dismissed"
    assert body["resolved_by_id"] == admin.id
    assert body["resolved_at"] is not None
    assert "no policy breach" in body["resolution_note"]
    assert "safety.report_resolved" in _notification_types(api, citizen)

    # A resolved report cannot be resolved again.
    again = api.post(
        f"/admin/safety-reports/{report['id']}/resolve",
        admin,
        json={"status": "resolved", "resolution_note": "Trying to resolve once more."},
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "ALREADY_RESOLVED"

    # A second report is resolved with suspension of the reported volunteer.
    second = api.post(
        "/safety/reports",
        citizen,
        json={
            "reported_account_id": volunteer.id,
            "category": "safety_concern",
            "description": "They threatened to share my home address with others.",
            "severity": "critical",
        },
    ).json()
    resolved = api.post(
        f"/admin/safety-reports/{second['id']}/resolve",
        admin,
        json={
            "status": "resolved",
            "resolution_note": "Suspended pending a full trust & safety review.",
            "suspend_reported_account": True,
            "suspend_reason": "Credible safety complaint under investigation",
        },
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "resolved"
    account = api.get(f"/admin/accounts/{volunteer.id}", admin).json()
    assert account["status"] == "suspended"
    assert account["suspended_reason"] == "Credible safety complaint under investigation"

    # Both resolutions are in the admin action trail and audit log.
    actions = api.get("/admin/actions?action=safety_report.resolve", admin).json()
    assert actions["total"] == 2
    first_action = next(a for a in actions["items"] if a["entity_id"] == report["id"])
    assert first_action["details"] == {"status": "dismissed", "suspended_account_id": None}
    second_action = next(a for a in actions["items"] if a["entity_id"] == second["id"])
    assert second_action["details"]["suspended_account_id"] == volunteer.id
    logs = api.get("/admin/audit-logs?action=safety_report.created", admin).json()
    assert logs["total"] == 2
    assert logs["items"][0]["entity_type"] == "safety_report"
    assert logs["items"][0]["actor_id"] == citizen.id


def test_safety_report_assignment_must_be_yours(api, admin, citizen, volunteer):
    request, assignment = _finished_not_confirmed(api, citizen, volunteer)
    stranger = api.ready_citizen(admin, "report-stranger")

    # A stranger cannot attach a report to somebody else's assignment.
    denied = api.post(
        "/safety/reports",
        stranger,
        json={
            "assignment_id": assignment["id"],
            "reported_account_id": volunteer.id,
            "category": "inappropriate_behaviour",
            "description": "I was not part of this assignment at all.",
        },
    )
    assert denied.status_code == 404
    assert denied.json()["error"]["code"] == "ASSIGNMENT_NOT_FOUND"

    missing = api.post(
        "/safety/reports",
        citizen,
        json={
            "assignment_id": str(uuid.uuid4()),
            "category": "other",
            "description": "Referring to an assignment that never existed.",
        },
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "ASSIGNMENT_NOT_FOUND"

    # Both parties may attach a report to their own shared assignment.
    for actor in (citizen, volunteer):
        response = api.post(
            "/safety/reports",
            actor,
            json={
                "assignment_id": assignment["id"],
                "request_id": request["id"],
                "category": "safety_concern",
                "description": f"Report filed by {actor.role} about this task experience.",
            },
        )
        assert response.status_code == 201, response.text
        report = response.json()
        assert report["assignment_id"] == assignment["id"]
        assert report["request_id"] == request["id"]
        assert report["severity"] == "medium"


# ── Trusted contacts ────────────────────────────────────────────
def test_trusted_contacts_crud_limits_and_validation(api, admin, citizen, volunteer):
    bad_phone = api.post(
        "/trusted-contacts",
        citizen,
        json={"name": "Ravi Kumar", "phone": "98765 43210"},
    )
    assert bad_phone.status_code == 422

    own_phone = api.post(
        "/trusted-contacts",
        citizen,
        json={"name": "Myself", "phone": citizen.phone},
    )
    assert own_phone.status_code == 409
    assert own_phone.json()["error"]["code"] == "OWN_PHONE"

    created = api.post(
        "/trusted-contacts",
        citizen,
        json={"name": "Ravi   Kumar", "phone": "+91 98123-45678", "relationship_label": "Brother"},
    )
    assert created.status_code == 201, created.text
    contact = created.json()
    assert contact["name"] == "Ravi Kumar"
    assert contact["phone"] == "+919812345678"
    assert contact["notify_on_sos"] is True
    assert contact["relationship_label"] == "Brother"

    duplicate = api.post(
        "/trusted-contacts",
        citizen,
        json={"name": "Ravi Again", "phone": "+919812345678"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "TRUSTED_CONTACT_EXISTS"

    listed = api.get("/trusted-contacts", citizen).json()
    assert [c["id"] for c in listed] == [contact["id"]]

    # Another account cannot see or modify this contact.
    other = api.ready_citizen(admin, "contact-stranger")
    assert api.get("/trusted-contacts", other).json() == []
    assert (
        api.patch(f"/trusted-contacts/{contact['id']}", other, json={"name": "Hijacked"}).status_code == 404
    )
    assert api.delete(f"/trusted-contacts/{contact['id']}", other).status_code == 404

    updated = api.patch(
        f"/trusted-contacts/{contact['id']}",
        citizen,
        json={"name": "Ravi K. Kumar", "relationship_label": None, "notify_on_sos": False},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "Ravi K. Kumar"
    assert updated.json()["relationship_label"] is None
    assert updated.json()["notify_on_sos"] is False
    assert updated.json()["phone"] == "+919812345678"

    # Add four more to hit the cap of five, then the sixth is rejected.
    for i in range(4):
        added = api.post(
            "/trusted-contacts",
            citizen,
            json={"name": f"Contact {i}", "phone": f"+91990000{i:04d}"},
        )
        assert added.status_code == 201, added.text
    overflow = api.post(
        "/trusted-contacts",
        citizen,
        json={"name": "One Too Many", "phone": "+919999999999"},
    )
    assert overflow.status_code == 409
    assert overflow.json()["error"]["code"] == "TRUSTED_CONTACT_LIMIT"

    removed = api.delete(f"/trusted-contacts/{contact['id']}", citizen)
    assert removed.status_code == 200
    assert removed.json()["code"] == "TRUSTED_CONTACT_DELETED"
    remaining = api.get("/trusted-contacts", citizen).json()
    assert len(remaining) == 4
    assert contact["id"] not in {c["id"] for c in remaining}
    assert api.delete(f"/trusted-contacts/{contact['id']}", citizen).status_code == 404

    # Trusted contacts are for citizens and volunteers only.
    assert (
        api.post(
            "/trusted-contacts", admin, json={"name": "For Admin", "phone": "+919812300000"}
        ).status_code
        == 403
    )
    vol_contact = api.post(
        "/trusted-contacts", volunteer, json={"name": "Volunteer Sister", "phone": "+919812300001"}
    )
    assert vol_contact.status_code == 201, vol_contact.text
    assert len(api.get("/trusted-contacts", volunteer).json()) == 1


# ── Disputes ────────────────────────────────────────────────────
def test_dispute_create_validation_and_parties(api, admin, citizen, volunteer):
    request, assignment = _finished_not_confirmed(api, citizen, volunteer)
    rid = request["id"]
    stranger = api.ready_citizen(admin, "dispute-stranger")

    # Reason must be at least 10 characters.
    short = api.post(f"/requests/{rid}/dispute", citizen, json={"reason": "too short"})
    assert short.status_code == 422

    # Only the two parties may open a dispute.
    assert (
        api.post(
            f"/requests/{rid}/dispute", stranger, json={"reason": "I am not part of this request."}
        ).status_code
        == 404
    )

    opened = api.post(
        f"/requests/{rid}/dispute",
        citizen,
        json={"reason": "The volunteer left before finishing the agreed cleaning work."},
    )
    assert opened.status_code == 201, opened.text
    dispute = opened.json()
    assert dispute["status"] == "open"
    assert dispute["request_id"] == rid
    assert dispute["assignment_id"] == assignment["id"]
    assert dispute["raised_by_id"] == citizen.id
    assert dispute["outcome"] is None
    assert dispute["resolved_at"] is None

    # Request and assignment both move to "disputed".
    req_view = api.get(f"/requests/{rid}", citizen).json()
    assert req_view["status"] == "disputed"
    task_view = api.get(f"/volunteer/tasks/{assignment['id']}", volunteer).json()
    assert task_view["status"] == "disputed"
    kinds = [e["event_type"] for e in api.get(f"/requests/{rid}/events", citizen).json()]
    assert "dispute.created" in kinds

    # The other party and the admins were notified.
    assert "dispute.opened" in _notification_types(api, volunteer)
    assert "admin.dispute_opened" in _notification_types(api, admin)

    # Only one open dispute per request.
    again = api.post(
        f"/requests/{rid}/dispute",
        volunteer,
        json={"reason": "I disagree with the claim and want it reviewed."},
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "DISPUTE_EXISTS"

    # Requests with no active assignment cannot be disputed.
    fresh = api.create_request(citizen, title="Fresh request with no volunteer")
    no_assign = api.post(
        f"/requests/{fresh['id']}/dispute",
        citizen,
        json={"reason": "Nobody has accepted this request yet."},
    )
    assert no_assign.status_code == 409
    assert no_assign.json()["error"]["code"] == "NO_ACTIVE_ASSIGNMENT"

    # Read access: both parties and admins, nobody else.
    assert api.get(f"/disputes/{dispute['id']}", citizen).status_code == 200
    assert api.get(f"/disputes/{dispute['id']}", volunteer).status_code == 200
    assert api.get(f"/disputes/{dispute['id']}", admin).status_code == 200
    hidden = api.get(f"/disputes/{dispute['id']}", stranger)
    assert hidden.status_code == 404
    assert hidden.json()["error"]["code"] == "DISPUTE_NOT_FOUND"
    assert [d["id"] for d in api.get("/disputes/me", citizen).json()] == [dispute["id"]]
    assert [d["id"] for d in api.get("/disputes/me", volunteer).json()] == [dispute["id"]]
    assert api.get("/disputes/me", stranger).json() == []

    # Admin listing filters by status.
    assert api.get("/admin/disputes?status=open", admin).json()["total"] == 1
    assert api.get("/admin/disputes?status=resolved", admin).json()["total"] == 0
    assert api.get("/admin/disputes", volunteer).status_code == 403

    # Two-task check: a volunteer may also raise a dispute (on a later request).
    request2, assignment2 = _finished_not_confirmed(api, citizen, volunteer, title="Second task to dispute")
    by_vol = api.post(
        f"/requests/{request2['id']}/dispute",
        volunteer,
        json={"reason": "The citizen asked for work outside the agreed scope."},
    )
    assert by_vol.status_code == 201, by_vol.text
    assert by_vol.json()["raised_by_id"] == volunteer.id
    assert "dispute.opened" in _notification_types(api, citizen)


def test_dispute_resolution_complete_task_awards_points(api, admin, citizen, volunteer):
    request, assignment = _finished_not_confirmed(api, citizen, volunteer)
    rid = request["id"]
    site = api.ready_volunteer(admin, "dispute-bystander", skills=["household_chores"])

    dispute = api.post(
        f"/requests/{rid}/dispute",
        citizen,
        json={"reason": "The volunteer says the work is done but I could not inspect it."},
    ).json()

    # Outcomes and notes are validated.
    bad_outcome = api.post(
        f"/admin/disputes/{dispute['id']}/resolve",
        admin,
        json={"outcome": "refund_everything", "resolution_note": "Unknown outcome"},
    )
    assert bad_outcome.status_code == 422
    short_note = api.post(
        f"/admin/disputes/{dispute['id']}/resolve",
        admin,
        json={"outcome": "complete_task", "resolution_note": "ok"},
    )
    assert short_note.status_code == 422

    # Non-admins cannot resolve.
    for actor in (citizen, volunteer, site):
        assert (
            api.post(
                f"/admin/disputes/{dispute['id']}/resolve",
                actor,
                json={"outcome": "complete_task", "resolution_note": "Let me resolve this myself."},
            ).status_code
            == 403
        )

    unknown = api.post(
        f"/admin/disputes/{uuid.uuid4()}/resolve",
        admin,
        json={"outcome": "complete_task", "resolution_note": "Dispute that does not exist."},
    )
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "DISPUTE_NOT_FOUND"

    resolved = api.post(
        f"/admin/disputes/{dispute['id']}/resolve",
        admin,
        json={
            "outcome": "complete_task",
            "resolution_note": "Completion photos and chat logs confirm the agreed work was finished.",
        },
    )
    assert resolved.status_code == 200, resolved.text
    body = resolved.json()
    assert body["status"] == "resolved"
    assert body["outcome"] == "complete_task"
    assert body["resolved_by_id"] == admin.id
    assert body["resolved_at"] is not None
    assert "Completion photos" in body["resolution_note"]

    # The task and request are completed and the volunteer earned points + badge.
    req_view = api.get(f"/requests/{rid}", citizen).json()
    assert req_view["status"] == "completed"
    task = api.get(f"/volunteer/tasks/{assignment['id']}", volunteer).json()
    assert task["status"] == "completed"
    points = api.get("/volunteer/points", volunteer).json()
    assert points["balance"] > 0
    assert points["completed_tasks"] == 1
    assert points["recent_transactions"][0]["reference"] == f"award:{assignment['id']}"
    assert [b["badge"]["code"] for b in points["badges"]] == ["first_help"]

    # Both parties get the resolution notification; admins get the action record.
    citizen_types = _notification_types(api, citizen)
    volunteer_types = _notification_types(api, volunteer)
    assert "dispute.resolved" in citizen_types
    assert "dispute.resolved" in volunteer_types
    assert "task.completion_confirmed" in citizen_types or "points.awarded" in volunteer_types
    events = [e["event_type"] for e in api.get(f"/requests/{rid}/events", citizen).json()]
    assert "dispute.resolved" in events
    assert "assignment.completed" in events
    actions = api.get("/admin/actions?action=dispute.resolve", admin).json()
    assert actions["total"] == 1
    assert actions["items"][0]["details"] == {
        "outcome": "complete_task",
        "request_id": rid,
    }

    # Resolving twice is rejected and no extra points are minted.
    again = api.post(
        f"/admin/disputes/{dispute['id']}/resolve",
        admin,
        json={"outcome": "complete_task", "resolution_note": "Trying to resolve a second time."},
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "ALREADY_RESOLVED"
    assert api.get("/volunteer/points", volunteer).json()["balance"] == points["balance"]


def test_dispute_resolution_cancel_and_reopen_outcomes(api, admin, citizen, volunteer):
    colleague = api.ready_volunteer(admin, "dispute-colleague", skills=["household_chores"])
    extra = api.ready_volunteer(admin, "dispute-extra", skills=["household_chores"])

    # ── cancel_task ────────────────────────────────────────────
    request = api.create_request(citizen, title="Task that will be canceled")
    rid = request["id"]
    primary_offer = api.make_offer(volunteer, rid, "I can help with this task.")
    colleague_offer = api.make_offer(colleague, rid, "I could take this over if needed.")
    selected = api.post(
        f"/requests/{rid}/select-volunteer", citizen, json={"offer_id": primary_offer["id"]}
    )
    assert selected.status_code == 201, selected.text
    assignment = selected.json()["assignment"]
    api.start_task(volunteer, assignment["id"])
    api.add_proof(volunteer, assignment["id"])
    api.finish_task(volunteer, assignment["id"])
    # Selecting the primary volunteer immediately closed the colleague's offer as rejected,
    # and the colleague was told someone else was chosen.
    assert (
        next(
            o for o in api.get(f"/requests/{rid}/offers", citizen).json() if o["id"] == colleague_offer["id"]
        )["status"]
        == "rejected"
    )
    assert any(
        n["type"] == "offer.not_selected" for n in api.get("/notifications", colleague).json()["items"]
    )

    dispute = api.post(
        f"/requests/{rid}/dispute",
        volunteer,
        json={"reason": "The citizen is not responding and I cannot safely continue."},
    ).json()
    canceled = api.post(
        f"/admin/disputes/{dispute['id']}/resolve",
        admin,
        json={
            "outcome": "cancel_task",
            "resolution_note": "Safety concern upheld; the request is canceled without penalty.",
        },
    )
    assert canceled.status_code == 200, canceled.text
    assert canceled.json()["outcome"] == "cancel_task"

    req_view = api.get(f"/requests/{rid}", citizen).json()
    assert req_view["status"] == "canceled"
    assert req_view["cancel_reason"] == "Canceled by support after dispute review"
    assert req_view["canceled_at"] is not None
    task = api.get(f"/volunteer/tasks/{assignment['id']}", volunteer).json()
    assert task["status"] == "canceled"
    assert "dispute review" in task["cancel_reason"]
    offers = api.get(f"/requests/{rid}/offers", citizen).json()
    assert next(o for o in offers if o["id"] == colleague_offer["id"])["status"] == "rejected"
    assert api.get("/volunteer/points", volunteer).json()["balance"] == 0

    events = api.get(f"/requests/{rid}/events", citizen).json()
    kinds = [e["event_type"] for e in events]
    assert "request.canceled" in kinds
    assert "dispute.resolved" in kinds
    resolved_event = next(e for e in events if e["event_type"] == "dispute.resolved")
    assert resolved_event["payload"]["outcome"] == "cancel_task"
    for actor in (citizen, volunteer):
        message = next(n for n in api.get("/notifications", actor).json()["items"] if n["type"] == "dispute.resolved")
        assert message["data"]["outcome"] == "cancel_task"
        assert "canceled" in message["body"]

    # Nothing further can be done with a canceled task.
    late = api.post(f"/volunteer/tasks/{assignment['id']}/cancel", volunteer, json={"reason": "Again"})
    assert late.status_code == 409
    assert late.json()["error"]["code"] == "INVALID_STATUS"

    # ── reopen ─────────────────────────────────────────────────
    request2 = api.create_request(citizen, title="Task that will be reopened")
    rid2 = request2["id"]
    offer2 = api.make_offer(volunteer, rid2, "I can help with this one.")
    extra_offer = api.make_offer(extra, rid2, "I can take this task today.")
    selected2 = api.post(
        f"/requests/{rid2}/select-volunteer", citizen, json={"offer_id": offer2["id"]}
    )
    assert selected2.status_code == 201, selected2.text
    assignment2 = selected2.json()["assignment"]
    api.start_task(volunteer, assignment2["id"])
    api.add_proof(volunteer, assignment2["id"])
    api.finish_task(volunteer, assignment2["id"])

    dispute2 = api.post(
        f"/requests/{rid2}/dispute",
        citizen,
        json={"reason": "The volunteer stopped responding halfway through the task."},
    ).json()
    reopened = api.post(
        f"/admin/disputes/{dispute2['id']}/resolve",
        admin,
        json={
            "outcome": "reopen",
            "resolution_note": "Original volunteer was unreachable; reopening for a new volunteer.",
        },
    )
    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["outcome"] == "reopen"

    req2_view = api.get(f"/requests/{rid2}", citizen).json()
    assert req2_view["status"] == "open"
    assert req2_view["completed_at"] is None
    assert req2_view["canceled_at"] is None
    assert req2_view["active_assignment_id"] is None
    assert req2_view["expires_at"] is not None
    old_task = api.get(f"/volunteer/tasks/{assignment2['id']}", volunteer).json()
    assert old_task["status"] == "canceled"
    assert "reopened" in old_task["cancel_reason"]

    # Pending offers from before the dispute were rejected and must be re-submitted.
    offers2 = {o["id"]: o["status"] for o in api.get(f"/requests/{rid2}/offers", citizen).json()}
    assert offers2[extra_offer["id"]] == "rejected"
    # The previous volunteer's offer remains a historical "selected" record and cannot be reused.
    assert offers2[offer2["id"]] == "selected"
    stale = api.post(f"/requests/{rid2}/select-volunteer", citizen, json={"offer_id": offer2["id"]})
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "OFFER_NOT_PENDING"

    # Volunteers whose offers were rejected (or selected) earlier cannot re-offer on the same request.
    for actor in (extra, volunteer):
        blocked = api.post(
            f"/volunteer/requests/{rid2}/offers", actor, json={"message": "Please let me try again."}
        )
        assert blocked.status_code == 409, blocked.text
        assert blocked.json()["error"]["code"] == "OFFER_NOT_ALLOWED"

    # A volunteer who has never offered on this request can pick it up now.
    newcomer = api.ready_volunteer(admin, "dispute-newcomer", skills=["household_chores"])
    new_offer = api.make_offer(newcomer, rid2, "I just saw this reopened request and can help.")
    assert new_offer["status"] == "pending"
    chosen = api.post(f"/requests/{rid2}/select-volunteer", citizen, json={"offer_id": new_offer["id"]})
    assert chosen.status_code == 201, chosen.text
    new_assignment = chosen.json()["assignment"]
    assert new_assignment["status"] == "assigned"
    assert new_assignment["id"] != assignment2["id"]
    assert api.get("/volunteer/points", volunteer).json()["balance"] == 0

    events2 = [e["event_type"] for e in api.get(f"/requests/{rid2}/events", citizen).json()]
    assert "request.reopened" in events2
    assert "dispute.resolved" in events2
    # The newly assigned volunteer can complete the task and earn points.
    api.start_task(newcomer, new_assignment["id"])
    api.add_proof(newcomer, new_assignment["id"])
    api.finish_task(newcomer, new_assignment["id"])
    confirmed = api.post(f"/requests/{rid2}/confirm-completion", citizen)
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["points_awarded"] > 0
    assert api.get("/volunteer/points", newcomer).json()["balance"] == confirmed.json()["points_awarded"]


# ── Admin console ───────────────────────────────────────────────
def test_admin_access_control_and_dashboard(api, admin, citizen, volunteer):
    new_vol = api.register_volunteer("dash-pending-vol", name="Pending Volunteer")
    pending = api.submit_verification(new_vol, None)
    assert pending["status"] == "pending"

    # Every admin endpoint is closed to non-admins.
    admin_paths = [
        ("get", "/admin/dashboard"),
        ("get", "/admin/accounts"),
        ("get", "/admin/categories"),
        ("get", "/admin/institutions"),
        ("get", "/admin/settings"),
        ("get", "/admin/audit-logs"),
        ("get", "/admin/actions"),
        ("get", "/admin/safety-reports"),
        ("get", "/admin/disputes"),
        ("get", "/admin/requests"),
        ("get", "/admin/sos"),
        ("get", "/admin/verifications"),
        ("get", "/admin/qualifications"),
    ]
    for method, path in admin_paths:
        for actor in (citizen, volunteer):
            response = getattr(api, method)(path, actor)
            assert response.status_code == 403, (path, actor.role, response.text)
            assert response.json()["error"]["code"] == "ROLE_FORBIDDEN", (path, actor.role)

    metrics = api.get("/admin/dashboard", admin)
    assert metrics.status_code == 200, metrics.text
    body = metrics.json()
    assert body["total_citizens"] >= 1
    assert body["total_volunteers"] >= 2
    assert body["approved_volunteers"] >= 1
    assert body["pending_verifications"] >= 1
    assert body["open_requests"] == 0
    assert body["active_assignments"] == 0
    assert body["completed_tasks"] == 0
    assert body["sos_events_total"] == 0
    assert body["safety_reports_open"] == 0
    assert body["disputes_open"] == 0
    assert body["pending_qualifications"] == 0
    assert body["points_awarded_total"] == 0
    assert body["generated_at"] is not None

    # One completed task moves the counters.
    request = api.create_request(citizen, title="Task counted in the dashboard")
    waiting = api.get("/admin/dashboard", admin).json()
    assert waiting["open_requests"] == 1
    assert waiting["active_assignments"] == 0
    assignment = api.assign(citizen, volunteer, request["id"])
    mid = api.get("/admin/dashboard", admin).json()
    assert mid["open_requests"] == 0  # no longer waiting for a volunteer
    assert mid["active_assignments"] == 1
    api.start_task(volunteer, assignment["id"])
    api.add_proof(volunteer, assignment["id"])
    api.finish_task(volunteer, assignment["id"])
    api.post(f"/requests/{request['id']}/confirm-completion", citizen).raise_for_status()
    after = api.get("/admin/dashboard", admin).json()
    assert after["completed_tasks"] == 1
    assert after["active_assignments"] == 0
    assert after["open_requests"] == 0
    assert after["points_awarded_total"] > 0

    # The admin request monitor can see and inspect the completed request.
    monitor = api.get("/admin/requests?status=completed", admin).json()
    assert monitor["total"] == 1
    assert monitor["items"][0]["id"] == request["id"]
    assert api.get(f"/admin/requests/{request['id']}", admin).status_code == 200
    assert api.get(f"/admin/assignments/{assignment['id']}", admin).json()["status"] == "completed"


def test_admin_account_suspend_restore_and_filters(api, admin, citizen, volunteer):
    other = api.ready_volunteer(admin, "acct-other", skills=["household_chores"], name="Other Helper")
    admin2 = api.make_admin("admin-2", name="Second Admin")
    reviewer = api.make_admin(
        "reviewer-1", role="institution_reviewer", institution_id=_institution_id(), name="Centre Reviewer"
    )

    all_accounts = api.get("/admin/accounts?page_size=100", admin).json()
    assert all_accounts["total"] == 6  # admin, admin2, reviewer, citizen, volunteer, other
    volunteers = api.get("/admin/accounts?role=volunteer&page_size=100", admin).json()
    assert {a["id"] for a in volunteers["items"]} == {volunteer.id, other.id}
    assert all(a["role"] == "volunteer" for a in volunteers["items"])
    by_search = api.get("/admin/accounts?search=Asha", admin).json()
    assert [a["id"] for a in by_search["items"]] == [citizen.id]
    reviewers = api.get("/admin/accounts?role=institution_reviewer", admin).json()
    assert [a["id"] for a in reviewers["items"]] == [reviewer.id]
    assert reviewers["items"][0]["institution_id"] is not None

    # Staff accounts and unknown accounts cannot be suspended here.
    for staff in (admin, reviewer):
        refused = api.post(
            f"/admin/accounts/{staff.id}/suspend", admin, json={"reason": "Trying to suspend staff"}
        )
        assert refused.status_code == 403
        assert refused.json()["error"]["code"] == "ROLE_FORBIDDEN"
    missing = api.post(
        f"/admin/accounts/{uuid.uuid4()}/suspend", admin, json={"reason": "Account does not exist"}
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "ACCOUNT_NOT_FOUND"

    # Validation on the payload.
    assert api.post(f"/admin/accounts/{other.id}/suspend", admin, json={"reason": ""}).status_code == 422
    assert (
        api.post(
            f"/admin/accounts/{other.id}/suspend", admin, json={"reason": "Abuse", "suspend_for_hours": 0}
        ).status_code
        == 422
    )

    # Restoring an account that is not suspended fails.
    not_suspended = api.post(
        f"/admin/accounts/{other.id}/restore", admin, json={"reason": "Nothing to restore"}
    )
    assert not_suspended.status_code == 409
    assert not_suspended.json()["error"]["code"] == "NOT_SUSPENDED"

    # Timed suspension.
    suspended = api.post(
        f"/admin/accounts/{other.id}/suspend",
        admin,
        json={"reason": "Repeated no-shows after accepting tasks", "suspend_for_hours": 24},
    )
    assert suspended.status_code == 200, suspended.text
    row = suspended.json()
    assert row["status"] == "suspended"
    assert row["suspended_reason"] == "Repeated no-shows after accepting tasks"
    assert row["suspended_at"] is not None
    assert row["suspended_until"] is not None
    assert row["suspended_until"] > row["suspended_at"]

    # Suspended accounts are blocked on every authenticated call and listed under status=suspended.
    locked_out = api.get("/auth/me", other)
    assert locked_out.status_code == 403
    assert locked_out.json()["error"]["code"] == "ACCOUNT_SUSPENDED"
    assert locked_out.json()["error"]["details"]["reason"] == "Repeated no-shows after accepting tasks"
    assert locked_out.json()["error"]["details"]["suspended_until"] is not None
    assert [a["id"] for a in api.get("/admin/accounts?status=suspended", admin).json()["items"]] == [other.id]

    # A second suspension is a conflict.
    twice = api.post(f"/admin/accounts/{other.id}/suspend", admin, json={"reason": "Suspending again"})
    assert twice.status_code == 409
    assert twice.json()["error"]["code"] == "ALREADY_SUSPENDED"

    # Restore clears the suspension and records both actions.
    restored = api.post(
        f"/admin/accounts/{other.id}/restore", admin, json={"reason": "Appeal accepted by support"}
    )
    assert restored.status_code == 200, restored.text
    row = restored.json()
    assert row["status"] == "active"
    assert row["suspended_reason"] is None
    assert row["suspended_at"] is None
    assert row["suspended_until"] is None

    # Old tokens were revoked by the suspension; signing in again issues a working token.
    still_stale = api.get("/auth/me", other)
    assert still_stale.status_code == 401
    assert still_stale.json()["error"]["code"] == "TOKEN_REVOKED"
    other.headers = api.headers(other.uid, other.phone)
    assert api.get("/auth/me", other).status_code == 200
    other_types = _notification_types(api, other)
    assert "account.suspended" in other_types
    assert "account.restored" in other_types

    actions = api.get("/admin/actions", admin).json()
    trail = [(a["action"], a["entity_id"]) for a in actions["items"]]
    assert ("account.suspend", other.id) in trail
    assert ("account.restore", other.id) in trail
    suspend_action = next(a for a in actions["items"] if a["action"] == "account.suspend")
    assert suspend_action["admin_id"] == admin.id
    assert suspend_action["reason"] == "Repeated no-shows after accepting tasks"
    assert suspend_action["details"] == {"suspend_for_hours": 24}
    restore_action = next(a for a in actions["items"] if a["action"] == "account.restore")
    assert restore_action["reason"] == "Appeal accepted by support"


def test_admin_categories_validation_and_updates(api, admin, citizen, volunteer):
    assert api.get("/admin/categories", volunteer).status_code == 403
    categories = api.get("/admin/categories", admin).json()
    by_slug = {c["slug"]: c for c in categories}
    assert {"daily_assistance", "medical_emergency", "specialized_services", "educational_support"}.issubset(by_slug)
    daily = by_slug["daily_assistance"]
    emergency = by_slug["medical_emergency"]
    teaching = by_slug["educational_support"]

    missing = api.patch(f"/admin/categories/{uuid.uuid4()}", admin, json={"name": "Ghost"})
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "CATEGORY_NOT_FOUND"

    # Ordinary edits work and are persisted + audited.
    updated = api.patch(
        f"/admin/categories/{daily['id']}",
        admin,
        json={
            "name": "Daily Household Assistance",
            "description": "Everyday help around the home.",
            "points_difficulty": 2,
            "min_volunteer_age": 17,
        },
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["name"] == "Daily Household Assistance"
    assert body["description"] == "Everyday help around the home."
    assert body["points_difficulty"] == 2
    assert body["min_volunteer_age"] == 17
    assert body["slug"] == "daily_assistance"
    # The citizen-facing taxonomy reflects the change.
    public = {c["slug"]: c for c in api.get("/categories", citizen).json()}
    assert public["daily_assistance"]["name"] == "Daily Household Assistance"

    # Emergency categories can never be lowered from high priority.
    lowered = api.patch(
        f"/admin/categories/{emergency['id']}", admin, json={"priority_tier": "low"}
    )
    assert lowered.status_code == 400
    assert lowered.json()["error"]["code"] == "INVALID_PRIORITY"
    same = api.patch(f"/admin/categories/{emergency['id']}", admin, json={"priority_tier": "high"})
    assert same.status_code == 200
    assert same.json()["priority_tier"] == "high"
    # Nor can an emergency category permit minors.
    emergency_minor = api.patch(f"/admin/categories/{emergency['id']}", admin, json={"allow_minor": True})
    assert emergency_minor.status_code == 400
    assert emergency_minor.json()["error"]["code"] == "MINOR_NOT_PERMITTED"

    # Seed data obeys the minors invariant too: medium-tier categories are not open
    # to minors, so editing them does not trip the allow_minor consistency check.
    assert teaching["allow_minor"] is False
    rename = api.patch(f"/admin/categories/{teaching['id']}", admin, json={"name": "Educational Support"})
    assert rename.status_code == 200, rename.text
    assert rename.json()["allow_minor"] is False

    # Minors are only permitted for low/low/non-emergency categories.
    curated = by_slug["safe_accompaniment"]  # medium priority, medium risk, no minors
    medium_minor = api.patch(f"/admin/categories/{curated['id']}", admin, json={"allow_minor": True})
    assert medium_minor.status_code == 400
    assert medium_minor.json()["error"]["code"] == "MINOR_NOT_PERMITTED"
    # Lowering the priority alone is not enough while the risk stays medium...
    tier = api.patch(f"/admin/categories/{curated['id']}", admin, json={"priority_tier": "low"})
    assert tier.status_code == 200
    assert tier.json()["allow_minor"] is False
    still_risky = api.patch(f"/admin/categories/{curated['id']}", admin, json={"allow_minor": True})
    assert still_risky.status_code == 400
    assert still_risky.json()["error"]["code"] == "MINOR_NOT_PERMITTED"
    # ...but once both priority and risk are low, minors may be allowed explicitly...
    low_risk = api.patch(
        f"/admin/categories/{curated['id']}", admin, json={"risk_level": "low", "allow_minor": True}
    )
    assert low_risk.status_code == 200, low_risk.text
    assert low_risk.json()["allow_minor"] is True
    # ...and raising priority again is refused while minors remain allowed.
    raised = api.patch(f"/admin/categories/{curated['id']}", admin, json={"priority_tier": "medium"})
    assert raised.status_code == 400
    assert raised.json()["error"]["code"] == "MINOR_NOT_PERMITTED"
    # Restore the curated category to its original configuration.
    restored = api.patch(
        f"/admin/categories/{curated['id']}",
        admin,
        json={"priority_tier": "medium", "risk_level": "medium", "allow_minor": False},
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["priority_tier"] == "medium"
    assert restored.json()["risk_level"] == "medium"
    assert restored.json()["allow_minor"] is False

    # List fields are validated.
    empty_subs = api.patch(f"/admin/categories/{daily['id']}", admin, json={"subcategories": []})
    assert empty_subs.status_code == 422
    assert empty_subs.json()["error"]["code"] == "INVALID_SUBCATEGORIES"
    cleaned = api.patch(
        f"/admin/categories/{daily['id']}", admin, json={"subcategories": ["Household Chores", "pet care"]}
    )
    assert cleaned.status_code == 200
    assert cleaned.json()["subcategories"] == ["household_chores", "pet_care"]
    bad_skill = api.patch(
        f"/admin/categories/{daily['id']}", admin, json={"required_skills": ["household_chores", "laser_eyes"]}
    )
    assert bad_skill.status_code == 422
    assert bad_skill.json()["error"]["code"] == "INVALID_SKILL"
    assert bad_skill.json()["error"]["details"]["unknown"] == ["laser_eyes"]
    good_skill = api.patch(
        f"/admin/categories/{daily['id']}", admin, json={"required_skills": ["household_chores"]}
    )
    assert good_skill.status_code == 200
    bad_qual = api.patch(
        f"/admin/categories/{daily['id']}", admin, json={"requires_qualifications": ["telepathy"]}
    )
    assert bad_qual.status_code == 422
    assert bad_qual.json()["error"]["code"] == "INVALID_QUALIFICATION"

    # A category with active requests cannot be deactivated, and inactive categories leave the public list.
    active_request = api.create_request(citizen, title="Active request blocking deactivation")
    in_use = api.patch(f"/admin/categories/{daily['id']}", admin, json={"is_active": False})
    assert in_use.status_code == 409
    assert in_use.json()["error"]["code"] == "CATEGORY_IN_USE"
    # Once the request is canceled, deactivation succeeds.
    api.post(f"/requests/{active_request['id']}/cancel", citizen).raise_for_status()
    off = api.patch(f"/admin/categories/{daily['id']}", admin, json={"is_active": False})
    assert off.status_code == 200, off.text
    assert off.json()["is_active"] is False
    assert "daily_assistance" not in {c["slug"] for c in api.get("/categories", citizen).json()}
    assert "daily_assistance" in {c["slug"] for c in api.get("/admin/categories", admin).json()}
    # Categories can no longer be used for new requests.
    blocked = api.post(
        "/requests",
        citizen,
        json={
            "title": "Should not be accepted",
            "description": "This category was deactivated by the admin a moment ago.",
            "category_slug": "daily_assistance",
            "location": {"latitude": 28.6139, "longitude": 77.209},
            "submit": True,
        },
    )
    assert blocked.status_code == 422 or blocked.status_code == 404

    actions = api.get("/admin/actions?action=category.update&page_size=100", admin).json()
    assert actions["total"] >= 4
    assert all(a["entity_type"] == "help_category" for a in actions["items"])


def test_admin_institutions_and_settings(api, admin, citizen, volunteer):
    seeded = api.get("/admin/institutions", admin).json()
    assert len(seeded) >= 1
    assert all({"id", "name", "institution_type", "city", "state", "is_active"} <= set(i) for i in seeded)

    created = api.post(
        "/admin/institutions",
        admin,
        json={
            "name": "  National   Institute of Skill Training ",
            "institution_type": "college",
            "city": "Pune",
            "state": "Maharashtra",
            "contact_email": "Office@NIST.example",
        },
    )
    assert created.status_code == 201, created.text
    inst = created.json()
    assert inst["name"] == "National Institute of Skill Training"
    assert inst["city"] == "Pune"
    assert inst["state"] == "Maharashtra"
    assert inst["is_active"] is True

    duplicate = api.post(
        "/admin/institutions",
        admin,
        json={
            "name": "National Institute of Skill Training",
            "institution_type": "ngo",
            "city": "Pune",
            "state": "Maharashtra",
        },
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "INSTITUTION_EXISTS"

    invalid_type = api.post(
        "/admin/institutions",
        admin,
        json={"name": "Bad Type Centre", "institution_type": "school", "city": "Pune", "state": "MH"},
    )
    assert invalid_type.status_code == 422

    # The new institution is immediately usable for volunteer registration.
    vol = api.register_volunteer(
        "inst-vol",
        dob="2009-02-01",
        volunteer_type="student",
        institution_id=inst["id"],
        guardian_consent=True,
        guardian_contact="+919811110000",
    )
    assert vol.id

    # Public taxonomy endpoint lists active institutions.
    public = api.get("/institutions", citizen).json()
    assert inst["id"] in {i["id"] for i in public}

    patched = api.patch(
        f"/admin/institutions/{inst['id']}",
        admin,
        json={"city": "Mumbai", "contact_email": "help@nist.example", "is_active": False},
    )
    assert patched.status_code == 200, patched.text
    row = patched.json()
    assert row["city"] == "Mumbai"
    assert row["is_active"] is False
    assert api.get("/admin/institutions", admin).json()
    assert inst["id"] not in {i["id"] for i in api.get("/institutions", citizen).json()}

    # Renaming to an existing institution name conflicts.
    other_existing = next(i for i in seeded if i["id"] != inst["id"])
    clash = api.patch(f"/admin/institutions/{inst['id']}", admin, json={"name": other_existing["name"]})
    assert clash.status_code == 409
    assert clash.json()["error"]["code"] == "INSTITUTION_EXISTS"
    missing = api.patch(f"/admin/institutions/{uuid.uuid4()}", admin, json={"city": "Nowhere"})
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "INSTITUTION_NOT_FOUND"

    # Re-activate for cleanliness of later assertions.
    assert (
        api.patch(f"/admin/institutions/{inst['id']}", admin, json={"is_active": True}).json()["is_active"]
        is True
    )

    # ── Settings ───────────────────────────────────────────────
    settings = api.get("/admin/settings", admin)
    assert settings.status_code == 200, settings.text
    by_key = {s["key"]: s for s in settings.json()}
    for key in (
        "matching_radius_km",
        "sos_radius_km",
        "points_base",
        "outbox_max_attempts",
        "default_official_emergency_number",
    ):
        assert key in by_key
        assert by_key[key]["is_override"] is False
    assert by_key["matching_radius_km"]["value"] == 10.0
    assert by_key["matching_radius_km"]["type"] == "float"
    assert by_key["sos_radius_km"]["value"] == 5.0
    assert by_key["default_official_emergency_number"]["value"] == "112"

    patched_setting = api.patch("/admin/settings/matching_radius_km", admin, json={"value": 12.5})
    assert patched_setting.status_code == 200, patched_setting.text
    body = patched_setting.json()
    assert body["value"] == 12.5
    assert body["default"] == 10.0
    assert body["is_override"] is True
    refreshed = {s["key"]: s for s in api.get("/admin/settings", admin).json()}
    assert refreshed["matching_radius_km"]["value"] == 12.5
    assert refreshed["matching_radius_km"]["is_override"] is True

    # Integer coercion & validation.
    int_setting = api.patch("/admin/settings/outbox_max_attempts", admin, json={"value": 3})
    assert int_setting.status_code == 200
    assert int_setting.json()["value"] == 3
    bool_setting = api.patch("/admin/settings/points_disabled_for_emergency", admin, json={"value": False})
    assert bool_setting.status_code == 200
    assert bool_setting.json()["value"] is False
    # Restore to the safe default for other tests.
    api.patch("/admin/settings/points_disabled_for_emergency", admin, json={"value": True}).raise_for_status()
    api.patch("/admin/settings/outbox_max_attempts", admin, json={"value": 5}).raise_for_status()

    bad_type = api.patch("/admin/settings/matching_radius_km", admin, json={"value": "far"})
    assert bad_type.status_code == 400
    assert bad_type.json()["error"]["code"] == "INVALID_SETTING"
    bad_int = api.patch("/admin/settings/outbox_max_attempts", admin, json={"value": "many"})
    assert bad_int.status_code == 400
    assert bad_int.json()["error"]["code"] == "INVALID_SETTING"
    bad_bool = api.patch("/admin/settings/task_proof_required", admin, json={"value": "yes"})
    assert bad_bool.status_code == 400
    assert bad_bool.json()["error"]["code"] == "INVALID_SETTING"
    zero_radius = api.patch("/admin/settings/matching_radius_km", admin, json={"value": 0})
    assert zero_radius.status_code == 400
    assert zero_radius.json()["error"]["code"] == "INVALID_SETTING"
    above_ceiling = api.patch("/admin/settings/matching_radius_km", admin, json={"value": 500})
    assert above_ceiling.status_code == 400
    assert above_ceiling.json()["error"]["code"] == "INVALID_SETTING"
    negative_hours = api.patch("/admin/settings/request_expiry_hours", admin, json={"value": -2})
    assert negative_hours.status_code == 400
    assert negative_hours.json()["error"]["code"] == "INVALID_SETTING"
    unknown = api.patch("/admin/settings/turbo_mode", admin, json={"value": True})
    assert unknown.status_code == 400
    assert unknown.json()["error"]["code"] == "UNKNOWN_SETTING"
    missing_field = api.patch("/admin/settings/matching_radius_km", admin, json={})
    assert missing_field.status_code == 422

    # Only admins may touch settings.
    for actor in (citizen, volunteer):
        assert api.get("/admin/settings", actor).status_code == 403
        assert api.patch("/admin/settings/matching_radius_km", actor, json={"value": 1}).status_code == 403
        assert api.get("/admin/institutions", actor).status_code == 403

    # Setting changes and institution changes are recorded in the admin trail.
    actions = api.get("/admin/actions?entity_type=platform_setting", admin).json()
    radius_action = next(a for a in actions["items"] if a["entity_id"] == "matching_radius_km")
    assert radius_action["action"] == "setting.update"
    assert radius_action["details"]["old"] == 10.0
    assert radius_action["details"]["new"] == 12.5
    inst_actions = api.get("/admin/actions?entity_type=institution", admin).json()
    kinds = [a["action"] for a in inst_actions["items"]]
    assert "institution.create" in kinds
    assert "institution.update" in kinds


def test_admin_audit_log_filters(api, admin, citizen, volunteer):
    # Generate a few known audit events.
    request = api.create_request(citizen, title="Audit trail request")
    api.post(f"/requests/{request['id']}/cancel", citizen).raise_for_status()
    done = api.complete_full_task(citizen, volunteer)
    reversed_txn = api.post(
        f"/admin/assignments/{done['assignment_id']}/reverse-points",
        admin,
        json={"reason": "Audit drill: reversing a pilot task"},
    )
    assert reversed_txn.status_code == 200, reversed_txn.text

    everything = api.get("/admin/audit-logs?page_size=100", admin).json()
    assert everything["total"] >= 3
    actions = {item["action"] for item in everything["items"]}
    assert {"request.created", "request.canceled", "task.completed"}.issubset(actions)

    prefix = api.get("/admin/audit-logs?action=request.", admin).json()
    assert prefix["total"] >= 2
    assert all(item["action"].startswith("request.") for item in prefix["items"])

    by_actor = api.get(f"/admin/audit-logs?actor_id={citizen.id}&page_size=100", admin).json()
    assert by_actor["total"] >= 2
    assert all(item["actor_id"] == citizen.id for item in by_actor["items"])

    by_entity = api.get("/admin/audit-logs?entity_type=assignment", admin).json()
    assert by_entity["total"] >= 1
    assert all(item["entity_type"] == "assignment" for item in by_entity["items"])

    none = api.get("/admin/audit-logs?action=does.not.exist", admin).json()
    assert none["total"] == 0
    assert none["items"] == []

    # Pagination shape.
    paged = api.get("/admin/audit-logs?page=1&page_size=2", admin).json()
    assert paged["page"] == 1
    assert paged["page_size"] == 2
    assert len(paged["items"]) == 2
    assert paged["items"][0]["created_at"] >= paged["items"][1]["created_at"]

    # Admin actions can be filtered by entity_type (the query was previously ignored).
    actions_trail = api.get("/admin/actions?entity_type=assignment", admin).json()
    assert actions_trail["total"] == 1
    assert actions_trail["items"][0]["action"] == "points.reverse"
    assert actions_trail["items"][0]["entity_id"] == done["assignment_id"]
    assert api.get("/admin/actions?entity_type=task", admin).json()["total"] == 0
    assert api.get("/admin/actions?action=points.adjust", admin).json()["total"] == 0
    assert api.get("/admin/actions", admin).json()["total"] >= actions_trail["total"]
