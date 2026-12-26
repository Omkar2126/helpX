"""Points ledger, feedback bonuses, rewards/redemption, certificates and leaderboard."""

from __future__ import annotations

from sqlalchemy import select

from app.db.session import get_session_factory
from app.models.account import Institution
from app.models.rewards import PointTransaction
from tests.conftest import PNG_BYTES


def _approve_qualification(api, admin, volunteer, qualification_type="first_aid", title="Certified First Aider"):
    created = api.post(
        "/volunteer/qualifications",
        volunteer,
        json={"qualification_type": qualification_type, "title": title, "issuing_body": "Red Cross"},
    )
    assert created.status_code == 201, created.text
    reviewed = api.post(
        f"/admin/qualifications/{created.json()['id']}/review",
        admin,
        json={"decision": "approve", "note": "Verified"},
    )
    assert reviewed.status_code == 200, reviewed.text
    return created.json()


def _institution_id() -> str:
    session = get_session_factory()()
    try:
        return str(session.scalar(select(Institution.id).order_by(Institution.name).limit(1)))
    finally:
        session.close()


def _ledger_references(volunteer_id: str) -> list[tuple[str, int]]:
    import uuid as _uuid

    session = get_session_factory()()
    try:
        rows = session.scalars(
            select(PointTransaction)
            .where(PointTransaction.volunteer_id == _uuid.UUID(volunteer_id))
            .order_by(PointTransaction.created_at.asc())
        ).all()
        return [(row.reference, row.points) for row in rows]
    finally:
        session.close()


def test_points_ledger_badges_and_feedback_bonus(api, citizen, volunteer):
    result = api.complete_full_task(citizen, volunteer)
    assignment_id = result["assignment_id"]
    confirm = result["confirm_response"]
    awarded = confirm["points_awarded"]
    assert awarded >= 10  # base 10 + low difficulty + duration (0 minutes)
    assert "First Helping Hand" in confirm["badges_awarded"]

    summary = api.get("/volunteer/points", volunteer).json()
    assert summary["balance"] == awarded
    assert summary["lifetime_earned"] == awarded
    assert summary["completed_tasks"] == 1
    assert summary["active_tasks"] == 0
    assert [b["badge"]["name"] for b in summary["badges"]] == ["First Helping Hand"]
    assert summary["badges"][0]["badge"]["code"] == "first_help"
    award_txn = summary["recent_transactions"][0]
    assert award_txn["txn_type"] == "award"
    assert award_txn["points"] == awarded
    assert award_txn["reference"] == f"award:{assignment_id}"
    assert award_txn["assignment_id"] == assignment_id

    # Duplicate confirmation never mints extra points.
    duplicate = api.post(f"/requests/{result['request_id']}/confirm-completion", citizen)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "ALREADY_COMPLETED"
    assert api.get("/volunteer/points", volunteer).json()["balance"] == awarded

    # 5-star feedback adds the 5-point bonus exactly once.
    feedback = api.post(
        f"/requests/{result['request_id']}/feedback",
        citizen,
        json={"rating": 5, "comment": "Fantastic help, very careful."},
    )
    assert feedback.status_code == 201, feedback.text
    assert feedback.json()["safety_issue_flag"] is False

    summary = api.get("/volunteer/points", volunteer).json()
    assert summary["balance"] == awarded + 5
    assert summary["lifetime_earned"] == awarded + 5
    bonus = summary["recent_transactions"][0]
    assert bonus["txn_type"] == "feedback_bonus"
    assert bonus["points"] == 5
    assert bonus["reference"] == f"feedback_bonus:{assignment_id}"

    again = api.post(
        f"/requests/{result['request_id']}/feedback", citizen, json={"rating": 5, "comment": "Again"}
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "FEEDBACK_EXISTS"
    assert api.get("/volunteer/points", volunteer).json()["balance"] == awarded + 5

    refs = _ledger_references(volunteer.id)
    assert refs == [
        (f"award:{assignment_id}", awarded),
        (f"feedback_bonus:{assignment_id}", 5),
    ]

    # The volunteer was notified about the award, rating and badge.
    kinds = {n["type"] for n in api.get("/notifications", volunteer).json()["items"]}
    assert {"points.awarded", "badge.earned", "feedback.received"}.issubset(kinds)


def test_feedback_safety_flag_blocks_bonus_and_auto_reports(api, admin, citizen, volunteer):
    result = api.complete_full_task(citizen, volunteer)
    awarded = result["confirm_response"]["points_awarded"]

    # 4/5-star feedback without a flag earns the smaller bonus (+2).
    feedback = api.post(
        f"/requests/{result['request_id']}/feedback",
        citizen,
        json={"rating": 4, "comment": "Good help overall, a little late."},
    )
    assert feedback.status_code == 201, feedback.text
    summary = api.get("/volunteer/points", volunteer).json()
    assert summary["balance"] == awarded + 2
    assert summary["recent_transactions"][0]["txn_type"] == "feedback_bonus"

    # A flagged completion adds no bonus at all and automatically opens a safety report.
    second = api.complete_full_task(citizen, volunteer)
    flagged = api.post(
        f"/requests/{second['request_id']}/feedback",
        citizen,
        json={
            "rating": 5,
            "comment": "The volunteer made me feel uncomfortable near the end.",
            "safety_issue_flag": True,
        },
    )
    assert flagged.status_code == 201, flagged.text
    assert flagged.json()["safety_issue_flag"] is True
    summary = api.get("/volunteer/points", volunteer).json()
    assert summary["balance"] == awarded + 2 + second["confirm_response"]["points_awarded"]
    assert all(t["txn_type"] != "feedback_bonus" or t["assignment_id"] != second["assignment_id"] for t in summary["recent_transactions"])

    my_reports = api.get("/safety/reports/me", citizen).json()
    assert len(my_reports) == 1
    report = my_reports[0]
    assert report["category"] == "safety_concern"
    assert report["severity"] == "high"
    assert report["status"] == "open"
    assert report["reported_account_id"] == volunteer.id
    assert report["assignment_id"] == second["assignment_id"]

    admin_reports = api.get("/admin/safety-reports?status=open", admin).json()
    assert any(r["id"] == report["id"] for r in admin_reports["items"])

    # A low rating (3 stars) on a third task gets no bonus either.
    third = api.complete_full_task(citizen, volunteer)
    low = api.post(
        f"/requests/{third['request_id']}/feedback",
        citizen,
        json={"rating": 3, "comment": "It was okay."},
    )
    assert low.status_code == 201
    assert api.get("/volunteer/points", volunteer).json()["balance"] == awarded + 2 + second["confirm_response"]["points_awarded"] + third["confirm_response"]["points_awarded"]


def test_emergency_completion_awards_no_points_or_badges(api, admin, citizen):
    qualified = api.ready_volunteer(admin, "emergency-vol", skills=["household_chores"])
    _approve_qualification(api, admin, qualified)

    request = api.create_request(
        citizen,
        category_slug="medical_emergency",
        subcategory="breathing_difficulty",
        title="My neighbour is not breathing properly",
        description="My elderly neighbour collapsed and is having trouble breathing. Please help now.",
    )
    rid = request["id"]
    offer = api.make_offer(qualified, rid, "I am first-aid certified, calling 112 now.")
    selected = api.post(f"/requests/{rid}/select-volunteer", citizen, json={"offer_id": offer["id"]})
    assert selected.status_code == 201, selected.text
    aid = selected.json()["assignment"]["id"]

    api.start_task(qualified, aid)
    api.add_proof(qualified, aid, caption="Stayed with the neighbour until the ambulance came")
    api.finish_task(qualified, aid, note="Neighbour is stable and with paramedics.")
    confirm = api.post(f"/requests/{rid}/confirm-completion", citizen)
    assert confirm.status_code == 200, confirm.text
    body = confirm.json()
    assert body["points_awarded"] == 0
    assert body["badges_awarded"] == []
    assert body["request"]["status"] == "completed"

    summary = api.get("/volunteer/points", qualified).json()
    assert summary["balance"] == 0
    assert summary["lifetime_earned"] == 0
    assert summary["completed_tasks"] == 1
    assert summary["badges"] == []
    assert summary["recent_transactions"] == []

    # Even 5-star feedback on an emergency response earns no bonus points.
    feedback = api.post(
        f"/requests/{rid}/feedback", citizen, json={"rating": 5, "comment": "Thank you for staying calm."}
    )
    assert feedback.status_code == 201
    assert api.get("/volunteer/points", qualified).json()["balance"] == 0
    assert _ledger_references(qualified.id) == []


def test_admin_adjust_and_reverse_points(api, admin, citizen, volunteer):
    # Positive admin adjustment.
    adjust = api.post(
        f"/admin/volunteers/{volunteer.id}/points/adjust",
        admin,
        json={"points": 30, "reason": "Pilot community outreach bonus"},
    )
    assert adjust.status_code == 200, adjust.text
    txn = adjust.json()
    assert txn["txn_type"] == "adjustment"
    assert txn["points"] == 30
    assert txn["reference"].startswith("adjust:")

    summary = api.get("/volunteer/points", volunteer).json()
    assert summary["balance"] == 30
    assert summary["lifetime_earned"] == 30

    # Negative adjustment larger than the balance is refused.
    too_much = api.post(
        f"/admin/volunteers/{volunteer.id}/points/adjust",
        admin,
        json={"points": -100, "reason": "Claw back more than exists"},
    )
    assert too_much.status_code == 409
    assert too_much.json()["error"]["code"] == "INSUFFICIENT_POINTS"

    # Zero adjustment and unknown volunteers are rejected.
    zero = api.post(
        f"/admin/volunteers/{volunteer.id}/points/adjust",
        admin,
        json={"points": 0, "reason": "Nothing to change"},
    )
    assert zero.status_code == 400
    assert zero.json()["error"]["code"] == "INVALID_POINTS"
    import uuid as _uuid

    unknown = api.post(
        f"/admin/volunteers/{_uuid.uuid4()}/points/adjust",
        admin,
        json={"points": 5, "reason": "Ghost volunteer"},
    )
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "VOLUNTEER_NOT_FOUND"

    # Regular accounts cannot adjust.
    assert api.post(
        f"/admin/volunteers/{volunteer.id}/points/adjust",
        volunteer,
        json={"points": 1000, "reason": "Give myself points"},
    ).status_code == 403

    # Complete a task + 5-star feedback, then reverse everything as an admin.
    result = api.complete_full_task(citizen, volunteer)
    feedback = api.post(
        f"/requests/{result['request_id']}/feedback",
        citizen,
        json={"rating": 5, "comment": "Great work."},
    )
    assert feedback.status_code == 201
    awarded_total = result["confirm_response"]["points_awarded"] + 5
    assert api.get("/volunteer/points", volunteer).json()["balance"] == 30 + awarded_total

    reversed_txn = api.post(
        f"/admin/assignments/{result['assignment_id']}/reverse-points",
        admin,
        json={"reason": "Duplicate pilot task discovered in audit"},
    )
    assert reversed_txn.status_code == 200, reversed_txn.text
    body = reversed_txn.json()
    assert body["txn_type"] == "reversal"
    assert body["points"] == -awarded_total
    assert body["reference"] == f"reverse:{result['assignment_id']}"
    assert api.get("/volunteer/points", volunteer).json()["balance"] == 30

    # Reversing twice is rejected.
    again = api.post(
        f"/admin/assignments/{result['assignment_id']}/reverse-points",
        admin,
        json={"reason": "Trying to reverse a second time"},
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "ALREADY_REVERSED"

    # An assignment with no points (canceled before completion) has nothing to reverse.
    canceled_request = api.create_request(citizen, title="Task that will be canceled")
    assignment = api.assign(citizen, volunteer, canceled_request["id"])
    api.post(f"/volunteer/tasks/{assignment['id']}/cancel", volunteer, json={"reason": "No longer available"})
    nothing = api.post(
        f"/admin/assignments/{assignment['id']}/reverse-points",
        admin,
        json={"reason": "Should find nothing to reverse"},
    )
    assert nothing.status_code == 409
    assert nothing.json()["error"]["code"] == "NOTHING_TO_REVERSE"

    # Both admin operations are written to the admin action log.
    actions = api.get("/admin/actions", admin).json()
    kinds = [item["action"] for item in actions["items"]]
    assert "points.adjust" in kinds
    assert "points.reverse" in kinds


def test_redeem_certificate_debits_ledger_and_public_verification(api, admin, citizen):
    volunteer = api.ready_volunteer(admin, "reward-vol", skills=["household_chores"], name="Vikram Volunteer")

    catalog = api.get("/volunteer/rewards").json()
    codes = [item["code"] for item in catalog]
    assert "community_helper_certificate" in codes
    cert_item = next(item for item in catalog if item["code"] == "community_helper_certificate")
    assert cert_item["points_cost"] == 50
    assert cert_item["requires_min_tasks"] == 1

    # Requirement not met (0 completed tasks) and no points yet.
    too_new = api.post("/volunteer/rewards/community_helper_certificate/redeem", volunteer)
    assert too_new.status_code == 409
    assert too_new.json()["error"]["code"] == "REWARD_TASK_REQUIREMENT"

    # Complete one task and add a manual adjustment so the balance exceeds 50.
    result = api.complete_full_task(citizen, volunteer)
    awarded = result["confirm_response"]["points_awarded"]
    feedback = api.post(
        f"/requests/{result['request_id']}/feedback", citizen, json={"rating": 5, "comment": "Excellent."}
    )
    assert feedback.status_code == 201
    api.post(
        f"/admin/volunteers/{volunteer.id}/points/adjust",
        admin,
        json={"points": 50, "reason": "Community award top-up"},
    ).raise_for_status()
    balance_before = awarded + 5 + 50
    assert api.get("/volunteer/points", volunteer).json()["balance"] == balance_before

    # Unknown reward code.
    unknown = api.post("/volunteer/rewards/does_not_exist/redeem", volunteer)
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "REWARD_NOT_FOUND"

    # Redeem the certificate.
    redeemed = api.post("/volunteer/rewards/community_helper_certificate/redeem", volunteer)
    assert redeemed.status_code == 201, redeemed.text
    certificate = redeemed.json()
    assert certificate["certificate_no"].startswith("HX-CERT-")
    assert certificate["title"] == "Community Helper Certificate"
    assert certificate["points_spent"] == 50
    assert certificate["status"] == "issued"
    assert certificate["reward_item"]["code"] == "community_helper_certificate"

    # The ledger was actually debited and shows the redemption entry.
    summary = api.get("/volunteer/points", volunteer).json()
    assert summary["balance"] == balance_before - 50
    assert summary["certificates_count"] == 1
    redemption = summary["recent_transactions"][0]
    assert redemption["txn_type"] == "redemption"
    assert redemption["points"] == -50
    assert redemption["reference"].startswith("redeem:")

    # A second redemption fails on insufficient balance (balance is now 15 or less).
    second = api.post("/volunteer/rewards/community_helper_certificate/redeem", volunteer)
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "INSUFFICIENT_POINTS"

    # The owner lists the certificate.
    mine = api.get("/volunteer/certificates", volunteer).json()
    assert mine["total"] == 1
    assert mine["items"][0]["certificate_no"] == certificate["certificate_no"]

    # Public verification works without authentication and is case-insensitive.
    number = certificate["certificate_no"]
    verified = api.get(f"/certificates/verify/{number.lower()}")
    assert verified.status_code == 200, verified.text
    body = verified.json()
    assert body["valid"] is True
    assert body["certificate_no"] == number
    assert body["title"] == "Community Helper Certificate"
    assert body["recipient_display_name"] == "Vikram V."
    assert body["status"] == "issued"
    assert body["issued_at"] is not None

    missing = api.get("/certificates/verify/HX-CERT-2026-DOESNOTEXIST").json()
    assert missing["valid"] is False
    assert missing["recipient_display_name"] is None

    # Certificate issuance is recorded for the volunteer and in the audit trail.
    kinds = {n["type"] for n in api.get("/notifications", volunteer).json()["items"]}
    assert "certificate.issued" in kinds
    logs = api.get("/admin/audit-logs?action=reward.redeemed", admin).json()
    assert logs["total"] == 1
    assert logs["items"][0]["details"]["certificate_no"] == number
    assert logs["items"][0]["details"]["points_spent"] == 50


def test_leaderboard_shows_only_opted_in_verified_adults(api, admin, citizen):
    # Opted-in adult with a completed, rated task.
    shown = api.ready_volunteer(admin, "leader-shown", skills=["household_chores"], name="Vikram Volunteer")
    result = api.complete_full_task(citizen, shown)
    api.post(
        f"/requests/{result['request_id']}/feedback", citizen, json={"rating": 5, "comment": "Superb."}
    ).raise_for_status()
    shown_points = api.get("/volunteer/points", shown).json()["balance"]

    # Adult who opted out of the leaderboard.
    hidden = api.ready_volunteer(
        admin,
        "leader-hidden",
        skills=["household_chores"],
        leaderboard_opt_in=False,
        name="Hidden Helper",
    )
    api.complete_full_task(citizen, hidden)

    # Minor volunteer (cannot opt in).
    minor = api.ready_volunteer(
        admin,
        "leader-minor",
        skills=["household_chores"],
        dob="2010-04-12",
        volunteer_type="student",
        institution_id=_institution_id(),
        guardian_consent=True,
        guardian_contact="+919811112222",
        sos_opt_in=False,
        leaderboard_opt_in=False,
        name="Meera Minor",
    )
    minor_opt_in = api.patch("/volunteer/profile", minor, json={"leaderboard_opt_in": True})
    assert minor_opt_in.status_code == 403
    assert minor_opt_in.json()["error"]["code"] == "MINOR_NOT_ELIGIBLE"
    api.complete_full_task(citizen, minor)

    board = api.get("/volunteer/leaderboard")
    assert board.status_code == 200, board.text
    body = board.json()
    assert "opted-in" in body["note"]
    assert [entry["volunteer_code"] for entry in body["entries"]] == [api.get("/volunteer/profile", shown).json()["volunteer_code"]]
    entry = body["entries"][0]
    assert entry["rank"] == 1
    assert entry["display_name"] == "Vikram V."
    assert entry["points"] == shown_points
    assert entry["completed_tasks"] == 1

    hidden_ids = {hidden.id, minor.id}
    assert all(entry["volunteer_code"] for entry in body["entries"])
    assert len(body["entries"]) == 1
    assert entry["volunteer_code"] is not None
    assert hidden_ids  # documented intent: neither hidden nor minor appear
