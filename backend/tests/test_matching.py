"""Matching engine: eligibility filters, ranking, nearby feed, radius and minor rules."""

from __future__ import annotations

from sqlalchemy import select

from app.db.session import get_session_factory
from app.models.account import Institution

DEFAULT_LAT = 28.6139
DEFAULT_LNG = 77.2090


def _institution_id() -> str:
    session = get_session_factory()()
    try:
        return str(session.scalar(select(Institution.id).order_by(Institution.name).limit(1)))
    finally:
        session.close()


def test_matching_preview_filters_and_ranks_candidates(api, admin, citizen):
    request = api.create_request(citizen)
    rid = request["id"]

    near = api.ready_volunteer(admin, "near-vol", skills=["household_chores"])
    mid = api.ready_volunteer(
        admin, "mid-vol", skills=["household_chores"], lat=28.6400, lng=DEFAULT_LNG
    )
    # Wrong skill.
    api.ready_volunteer(admin, "noskill-vol", skills=["tutoring"])
    # Not available.
    api.ready_volunteer(admin, "offline-vol", skills=["household_chores"], available=False)
    # Too far for the default 10 km matching radius.
    api.ready_volunteer(
        admin, "far-vol", skills=["household_chores"], lat=28.8000, lng=DEFAULT_LNG, service_radius_km=25.0
    )
    # Unverified volunteer with a complete-looking profile.
    unverified = api.register_volunteer("unverified-vol", name="Usha Unverified")
    assert api.put("/volunteer/skills", unverified, json={"skill_codes": ["household_chores"]}).status_code == 200
    assert (
        api.patch("/volunteer/profile", unverified, json={"service_radius_km": 10.0}).status_code == 200
    )
    assert api.put("/volunteer/location", unverified, json={"latitude": DEFAULT_LAT, "longitude": DEFAULT_LNG}).status_code == 200

    preview = api.get(f"/admin/requests/{rid}/matching", admin)
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["request_id"] == rid
    assert body["category_slug"] == "daily_assistance"
    assert body["subcategory"] == "household_chores"
    assert body["total_candidates"] == 2
    ids = [c["volunteer_id"] for c in body["candidates"]]
    assert ids == [near.id, mid.id]

    first, second = body["candidates"]
    assert first["score"] > second["score"]
    assert first["volunteer_code"].startswith("HX-V-")
    assert first["distance_km"] < 0.1
    assert 2.5 < second["distance_km"] < 3.3
    assert set(first["breakdown"]) == {"distance", "skills", "experience", "rating", "availability"}
    assert first["breakdown"]["distance"] == 1.0
    assert second["breakdown"]["distance"] < 0.8

    # A tighter radius override drops the farther volunteer.
    tight = api.get(f"/admin/requests/{rid}/matching?radius_km=1", admin).json()
    assert [c["volunteer_id"] for c in tight["candidates"]] == [near.id]
    assert tight["radius_km"] == 1.0

    # Radius above the configured ceiling is rejected by validation.
    too_big = api.get(f"/admin/requests/{rid}/matching?radius_km=500", admin)
    assert too_big.status_code == 422

    # Volunteers cannot read admin matching.
    denied = api.get(f"/admin/requests/{rid}/matching", near)
    assert denied.status_code == 403


def test_feed_radius_eligibility_and_offer_radius(api, admin, citizen):
    request = api.create_request(citizen)
    rid = request["id"]

    # Volunteer with a tiny service radius parked elsewhere never sees either request.
    far_request = api.create_request(citizen, lat=28.6590, lng=DEFAULT_LNG, title="Request five km north")
    tight = api.ready_volunteer(
        admin, "tiny-radius-vol", skills=["household_chores"], lat=28.7000, lng=DEFAULT_LNG, service_radius_km=2.0
    )
    tight_feed = api.get("/volunteer/requests/nearby", tight).json()
    assert tight_feed["total"] == 0
    assert api.get(f"/volunteer/requests/{rid}", tight).json()["eligibility"]["eligible"] is False

    # Wrong-skill volunteer sees both nearby requests, but they are ineligible.
    wrong = api.ready_volunteer(admin, "wrong-skill-vol", skills=["tutoring"])
    feed = api.get("/volunteer/requests/nearby", wrong).json()
    assert {item["id"] for item in feed["items"]} == {rid, far_request["id"]}
    detail = api.get(f"/volunteer/requests/{rid}", wrong).json()
    assert detail["eligibility"]["eligible"] is False
    reasons_text = " ".join(detail["eligibility"]["reasons"])
    assert "missing_skill:household_chores" in reasons_text
    denied = api.post(f"/volunteer/requests/{rid}/offers", wrong, json={"message": "I can try"})
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "NOT_ELIGIBLE"
    assert "missing_skill:household_chores" in denied.json()["error"]["details"]["reasons"]

    # Unavailable volunteer cannot offer (profile must be marked available).
    offline = api.ready_volunteer(admin, "offline-offer-vol", skills=["household_chores"], available=False)
    unavailable = api.post(f"/volunteer/requests/{rid}/offers", offline, json={"message": "Available soon"})
    assert unavailable.status_code == 409
    assert unavailable.json()["error"]["code"] == "VOLUNTEER_NOT_AVAILABLE"

    # Volunteer located ~20 km away with a wide personal radius sees it in the feed,
    # but the platform matching radius (10 km) rejects the offer as outside radius.
    wide = api.ready_volunteer(
        admin, "wide-radius-vol", skills=["household_chores"], lat=28.8000, lng=DEFAULT_LNG, service_radius_km=25.0
    )
    wide_feed = api.get("/volunteer/requests/nearby", wide).json()
    assert rid in {item["id"] for item in wide_feed["items"]}
    too_far = api.post(f"/volunteer/requests/{rid}/offers", wide, json={"message": "I can travel"})
    assert too_far.status_code == 403
    assert too_far.json()["error"]["code"] == "NOT_ELIGIBLE"
    assert "outside_service_radius" in too_far.json()["error"]["details"]["reasons"]

    # A matching volunteer offers successfully and is told their offer status in the feed.
    good = api.ready_volunteer(admin, "good-vol", skills=["household_chores"])
    offer = api.make_offer(good, rid, "Happy to help with the kitchen.")
    good_detail = api.get(f"/volunteer/requests/{rid}", good).json()
    assert good_detail["eligibility"]["eligible"] is True
    assert good_detail["my_offer"]["id"] == offer["id"]
    after = api.get("/volunteer/requests/nearby", good).json()
    row = next(item for item in after["items"] if item["id"] == rid)
    assert row["my_offer_status"] == "pending"
    # The request is now "offers_received" and still visible to the volunteer feed.
    owner_offers = api.get(f"/requests/{rid}/offers", citizen).json()
    assert len(owner_offers) == 1
    assert owner_offers[0]["volunteer"]["volunteer_code"].startswith("HX-V-")


def test_minor_volunteer_only_eligible_for_low_risk_categories(api, admin, citizen):
    institution_id = _institution_id()
    minor = api.ready_volunteer(
        admin,
        "minor-match-vol",
        skills=["household_chores", "tutoring"],
        dob="2010-04-12",
        volunteer_type="student",
        institution_id=institution_id,
        guardian_consent=True,
        guardian_contact="+919811112222",
        name="Meera Minor",
        sos_opt_in=False,
        leaderboard_opt_in=False,
    )
    me = api.get("/volunteer/profile", minor).json()
    assert me["is_minor"] is True
    assert me["volunteer_type"] == "student"

    # Low-priority, low-risk, non-emergency request: a supervised minor may help.
    daily = api.create_request(citizen, title="Light kitchen tidying")
    assert api.get(f"/volunteer/requests/{daily['id']}", minor).json()["eligibility"]["eligible"] is True

    # Medium tier (educational support) is not available to minors even with the skill.
    tutoring = api.create_request(
        citizen,
        category_slug="educational_support",
        subcategory="tutoring",
        title="Help with basic maths homework",
        description="My child needs help understanding fractions and basic maths homework.",
    )
    tutoring_detail = api.get(f"/volunteer/requests/{tutoring['id']}", minor).json()
    assert tutoring_detail["eligibility"]["eligible"] is False
    assert "minor_not_permitted" in tutoring_detail["eligibility"]["reasons"]
    denied = api.post(
        f"/volunteer/requests/{tutoring['id']}/offers", minor, json={"message": "I can tutor"}
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "NOT_ELIGIBLE"

    # High-risk specialised work is never open to minors.
    electrical = api.create_request(
        citizen,
        category_slug="specialized_services",
        subcategory="electrical_repair",
        title="Socket keeps sparking",
        description="A kitchen socket sparks whenever I plug in the kettle. Please help.",
    )
    electrical_detail = api.get(f"/volunteer/requests/{electrical['id']}", minor).json()
    assert electrical_detail["eligibility"]["eligible"] is False
    assert "minor_not_permitted" in electrical_detail["eligibility"]["reasons"]
    denied = api.post(
        f"/volunteer/requests/{electrical['id']}/offers", minor, json={"message": "I can fix it"}
    )
    assert denied.status_code == 403

    # Admin matching preview includes the minor only for the permitted request.
    daily_match = api.get(f"/admin/requests/{daily['id']}/matching", admin).json()
    assert minor.id in {c["volunteer_id"] for c in daily_match["candidates"]}
    electrical_match = api.get(f"/admin/requests/{electrical['id']}/matching", admin).json()
    assert minor.id not in {c["volunteer_id"] for c in electrical_match["candidates"]}


def test_workload_cap_excludes_busy_volunteer_from_matching(api, admin, citizen, db):
    from app.services.settings import set_setting

    set_setting(db, "max_active_tasks_per_volunteer", 1)
    db.commit()

    volunteer = api.ready_volunteer(admin, "busy-vol", skills=["household_chores"])
    first = api.create_request(citizen, title="First task for the busy volunteer")
    assignment = api.assign(citizen, volunteer, first["id"])

    second = api.create_request(citizen, title="Second task while first is active")
    preview = api.get(f"/admin/requests/{second['id']}/matching", admin).json()
    assert volunteer.id not in {c["volunteer_id"] for c in preview["candidates"]}

    # The busy volunteer is still shown the request in the feed, flagged ineligible.
    detail = api.get(f"/volunteer/requests/{second['id']}", volunteer).json()
    assert detail["eligibility"]["eligible"] is False
    assert "workload_cap_reached" in detail["eligibility"]["reasons"]
    denied = api.post(
        f"/volunteer/requests/{second['id']}/offers", volunteer, json={"message": "I can do both"}
    )
    assert denied.status_code == 403
    assert "workload_cap_reached" in denied.json()["error"]["details"]["reasons"]

    # Cancelling the active task frees capacity again.
    canceled = api.post(f"/volunteer/tasks/{assignment['id']}/cancel", volunteer, json={"reason": "Not able to help"})
    assert canceled.status_code == 200, canceled.text
    preview_after = api.get(f"/admin/requests/{second['id']}/matching", admin).json()
    assert volunteer.id in {c["volunteer_id"] for c in preview_after["candidates"]}
