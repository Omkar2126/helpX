"""Verification workflow, reviewer scoping, documents and qualifications."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from app.core.time import utcnow
from app.db.session import get_session_factory
from app.models.account import Institution
from app.models.enums import QualificationStatus, ScanStatus, VerificationStatus
from app.models.verification import IdentityVerification
from app.services.verifications import expire_verifications
from tests.conftest import API, PDF_BYTES, PNG_BYTES


def _institutions():
    session = get_session_factory()()
    try:
        return list(session.scalars(select(Institution).order_by(Institution.name)).all())
    finally:
        session.close()


def _upload_result(ticket_id: str, document_type: str = "id_card"):
    return {"document_id": ticket_id, "document_type": document_type}


def test_full_verification_flow_issues_volunteer_code(api, admin):
    volunteer = api.register_volunteer("verify-vol-1")
    # Unverified volunteer gets no volunteer code yet.
    assert api.get("/volunteer/profile", volunteer).json()["volunteer_code"] is None

    created = api.post("/verifications/me", volunteer, json={"document_type": "aadhaar"})
    assert created.status_code == 201, created.text
    verification = created.json()
    assert verification["status"] == "draft"
    verification_id = verification["id"]

    # Cannot submit without a document.
    early = api.post(f"/verifications/{verification_id}/submit", volunteer)
    assert early.status_code == 422
    assert early.json()["error"]["code"] == "DOCUMENTS_REQUIRED"

    # Uploading without PUT-ing bytes cannot be completed.
    ticket = api.upload_document(volunteer, verification_id, complete=False)
    doc_id = ticket["document_id"]
    missing = api.post(f"/verifications/documents/{doc_id}/complete", volunteer)
    assert missing.status_code == 409
    assert missing.json()["error"]["code"] == "UPLOAD_NOT_FOUND"

    # Complete upload with bytes.
    put = api.client.put(
        ticket["upload_url"], content=PNG_BYTES, headers={**ticket["headers"], "Content-Type": "image/png"}
    )
    assert put.status_code == 200, put.text
    done = api.post(f"/verifications/documents/{doc_id}/complete", volunteer)
    assert done.status_code == 200, done.text
    assert done.json()["scan_status"] in ("clean", "unscanned")
    assert done.json()["uploaded_at"] is not None

    # Student verification requires an institution on the profile; adult volunteer is fine.
    submitted = api.post(f"/verifications/{verification_id}/submit", volunteer)
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "pending"

    # Documents are frozen while under review.
    frozen = api.post(
        f"/verifications/{verification_id}/documents/upload-url",
        volunteer,
        json={"document_type": "id_card", "content_type": "image/png", "size_bytes": 10},
    )
    assert frozen.status_code == 409
    assert frozen.json()["error"]["code"] == "VERIFICATION_NOT_EDITABLE"

    # Applicant cannot decide their own verification.
    self_decide = api.post(
        f"/admin/verifications/{verification_id}/decision",
        volunteer,
        json={"decision": "approve"},
    )
    assert self_decide.status_code == 403

    pending_list = api.get("/admin/verifications?status=pending", admin).json()
    assert pending_list["total"] == 1
    assert pending_list["items"][0]["applicant_name"] == "Vikram Volunteer"

    # Reviewer downloads the document through a short-lived signed URL.
    download = api.get(
        f"/admin/verifications/{verification_id}/documents/{doc_id}/download-url", admin
    )
    assert download.status_code == 200, download.text
    signed = download.json()
    assert signed["url"].startswith("http://testserver/")
    fetched = api.client.get(signed["url"])
    assert fetched.status_code == 200
    assert fetched.content == PNG_BYTES

    # Tampering with the signature is rejected.
    tampered = api.client.get(signed["url"] + "0")
    assert tampered.status_code in (400, 401, 403)

    # Approve -> verification status, human-readable volunteer code, permissions.
    decided = api.post(
        f"/admin/verifications/{verification_id}/decision", admin, json={"decision": "approve"}
    )
    assert decided.status_code == 200, decided.text
    body = decided.json()
    assert body["status"] == "approved"
    assert body["reviewed_by_id"] == admin.id
    assert body["expires_at"] is not None

    profile = api.get("/volunteer/profile", volunteer).json()
    assert profile["verified"] is True
    assert profile["volunteer_code"].startswith("HX-V-")
    assert len(profile["volunteer_code"]) <= 20

    me = api.get("/auth/me", volunteer).json()
    assert me["permissions"]["is_verified"] is True

    # Deciding twice is rejected.
    again = api.post(
        f"/admin/verifications/{verification_id}/decision", admin, json={"decision": "approve"}
    )
    assert again.status_code == 409

    # Revoke -> verified flag goes away, volunteer becomes unavailable & opts out of SOS.
    revoked = api.post(
        f"/admin/verifications/{verification_id}/revoke",
        admin,
        json={"reason": "Document could not be authenticated"},
    )
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()["status"] == "revoked"
    profile = api.get("/volunteer/profile", volunteer).json()
    assert profile["verified"] is False
    assert profile["is_available"] is False
    assert profile["sos_opt_in"] is False


def test_reviewer_sees_only_their_institution_students(api, admin):
    institutions = _institutions()
    inst_a, inst_b = institutions[0], institutions[1]
    reviewer_a = api.make_admin(
        "rev-a", role="institution_reviewer", institution_id=str(inst_a.id), name="Rita Reviewer"
    )

    student_a = api.register_volunteer(
        "student-a",
        dob="2007-05-01",
        volunteer_type="student",
        institution_id=str(inst_a.id),
        guardian_consent=True,
        guardian_contact="+919800000001",
    )
    student_b = api.register_volunteer(
        "student-b",
        dob="2007-06-01",
        volunteer_type="student",
        institution_id=str(inst_b.id),
        guardian_consent=True,
        guardian_contact="+919800000002",
    )
    citizen = api.register_citizen("cit-verify")

    v_a = api.submit_verification(student_a, None)
    v_b = api.submit_verification(student_b, None)
    v_c = api.submit_verification(citizen, None)
    assert v_a["status"] == "pending" and v_b["status"] == "pending" and v_c["status"] == "pending"

    listing = api.get("/admin/verifications", reviewer_a).json()
    assert listing["total"] == 1
    assert listing["items"][0]["id"] == v_a["id"]
    assert listing["items"][0]["institution_name"] == inst_a.name

    # Out-of-scope reads and decisions are forbidden.
    for verification_id in (v_b["id"], v_c["id"]):
        read = api.get(f"/admin/verifications/{verification_id}", reviewer_a)
        assert read.status_code == 403
        assert read.json()["error"]["code"] == "REVIEWER_OUT_OF_SCOPE"
        decide = api.post(
            f"/admin/verifications/{verification_id}/decision",
            reviewer_a,
            json={"decision": "approve"},
        )
        assert decide.status_code == 403

    # In-scope approval succeeds and the reviewer shows up as reviewer.
    decide = api.post(
        f"/admin/verifications/{v_a['id']}/decision",
        reviewer_a,
        json={"decision": "approve"},
    )
    assert decide.status_code == 200, decide.text
    assert decide.json()["reviewed_by_id"] == reviewer_a.id

    # A reviewer cannot revoke; that is admin-only.
    revoke = api.post(
        f"/admin/verifications/{v_a['id']}/revoke", reviewer_a, json={"reason": "Not allowed"}
    )
    assert revoke.status_code == 403

    # Reviewer cannot touch admin-only surfaces even for their own institution.
    assert api.get("/admin/settings", reviewer_a).status_code == 403
    assert api.post(
        f"/admin/accounts/{student_a.id}/suspend", reviewer_a, json={"reason": "No"}
    ).status_code == 403


def test_minor_volunteer_requires_guardian_consent_and_institution(api, admin):
    inst = _institutions()[0]

    # Under 18 without guardian consent / institution cannot even register.
    token_headers = api.headers("minor-bad")
    bad = api.client.post(
        f"{API}/auth/register",
        headers=token_headers,
        json={
            "role": "volunteer",
            "full_name": "Too Young",
            "volunteer_type": "adult",
            "date_of_birth": "2010-01-01",
        },
    )
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "VALIDATION_ERROR"
    # A student under 18 without guardian consent is still rejected.
    student_bad = api.client.post(
        f"{API}/auth/register",
        headers=api.headers("minor-bad-2", api.next_phone()),
        json={
            "role": "volunteer",
            "full_name": "Too Young Student",
            "volunteer_type": "student",
            "date_of_birth": "2010-01-01",
            "institution_id": str(inst.id),
            "guardian_consent": False,
        },
    )
    assert student_bad.status_code == 422
    assert student_bad.json()["error"]["code"] == "VALIDATION_ERROR"

    minor = api.register_volunteer(
        "minor-ok",
        name="Meera Minor",
        dob="2010-04-12",
        volunteer_type="student",
        institution_id=str(inst.id),
        guardian_consent=True,
        guardian_contact="+919811112222",
    )
    me = api.get("/auth/me", minor).json()
    assert me["volunteer_profile"]["is_minor"] is True

    verification = api.submit_verification(minor, admin)
    assert verification["status"] == "approved"
    assert verification["guardian_consent"] is True
    assert verification["institution_id"] == str(inst.id)
    assert verification["applicant_is_minor"] in (None, True)

    # Minor volunteer needs a fresh location before browsing (standard requirement).
    assert api.get("/volunteer/requests/nearby", minor).json()["error"]["code"] == "LOCATION_REQUIRED"
    assert (
        api.put("/volunteer/location", minor, json={"latitude": 28.6139, "longitude": 77.209}).status_code
        == 200
    )
    feed = api.get("/volunteer/requests/nearby", minor)
    assert feed.status_code == 200, feed.text
    # Minors are never eligible to receive SOS alerts.
    assert api.get("/auth/me", minor).json()["permissions"]["can_receive_sos_alerts"] is False


def test_reject_and_resubmission_lifecycle(api, admin):
    citizen = api.register_citizen("reject-cit")
    created = api.post("/verifications/me", citizen, json={"document_type": "id_card"}).json()
    vid = created["id"]
    api.upload_document(citizen, vid, content=PDF_BYTES, content_type="application/pdf", filename="id.pdf")
    assert api.post(f"/verifications/{vid}/submit", citizen).status_code == 200

    # Rejection requires a meaningful reason.
    no_reason = api.post(
        f"/admin/verifications/{vid}/decision", admin, json={"decision": "reject"}
    )
    assert no_reason.status_code == 422
    assert no_reason.json()["error"]["code"] == "VALIDATION_ERROR"

    resub = api.post(
        f"/admin/verifications/{vid}/decision",
        admin,
        json={"decision": "request_resubmission", "reason": "The photo is blurry"},
    )
    assert resub.status_code == 200
    assert resub.json()["status"] == "resubmission_requested"
    assert resub.json()["decision_reason"] == "The photo is blurry"

    # Applicant can add another document and resubmit.
    api.upload_document(citizen, vid, content=PNG_BYTES, content_type="image/png")
    again = api.post(f"/verifications/{vid}/submit", citizen)
    assert again.status_code == 200
    assert again.json()["status"] == "pending"
    assert len(again.json()["documents"]) == 2

    rejected = api.post(
        f"/admin/verifications/{vid}/decision",
        admin,
        json={"decision": "reject", "reason": "Name does not match records"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"

    # After rejection a fresh application can be created and is a new record.
    fresh = api.post("/verifications/me", citizen, json={"document_type": "passport"})
    assert fresh.status_code == 201
    assert fresh.json()["id"] != vid
    assert fresh.json()["status"] == "draft"

    # Notifications were created for the applicant.
    inbox = api.get("/notifications", citizen).json()
    types = {n["type"] for n in inbox["items"]}
    assert "verification.resubmission_requested" in types
    assert "verification.rejected" in types


def test_document_validation_and_ownership(api, admin):
    owner = api.register_citizen("doc-owner")
    other = api.register_citizen("doc-other")
    created = api.post("/verifications/me", owner, json={"document_type": "id_card"}).json()
    vid = created["id"]

    # Executable / unsupported content types are refused.
    exe = api.post(
        f"/verifications/{vid}/documents/upload-url",
        owner,
        json={"document_type": "id_card", "content_type": "application/x-msdownload", "size_bytes": 100},
    )
    assert exe.status_code == 422
    assert exe.json()["error"]["code"] == "UNSUPPORTED_FILE_TYPE"

    # Another account cannot see or upload to this verification.
    foreign = api.post(
        f"/verifications/{vid}/documents/upload-url",
        other,
        json={"document_type": "id_card", "content_type": "image/png", "size_bytes": 100},
    )
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "VERIFICATION_NOT_FOUND"

    ticket = api.upload_document(owner, vid, complete=False)
    # Upload URL is signed and expires; stripping the signature blocks the upload.
    base_url = ticket["upload_url"].split("?")[0]
    unsigned = api.client.put(base_url, content=PNG_BYTES, headers={"Content-Type": "image/png"})
    assert unsigned.status_code in (401, 403, 422)

    # Other accounts cannot complete someone else's document upload.
    api.client.put(
        ticket["upload_url"], content=PNG_BYTES, headers={**ticket["headers"], "Content-Type": "image/png"}
    )
    stolen = api.post(f"/verifications/documents/{ticket['document_id']}/complete", other)
    assert stolen.status_code == 404

    # Documents cannot be read by the applicant through the admin download endpoint.
    self_read = api.get(
        f"/admin/verifications/{vid}/documents/{ticket['document_id']}/download-url", owner
    )
    assert self_read.status_code == 403


def test_qualifications_review_and_expiry(api, admin, volunteer, db):
    created = api.post(
        "/volunteer/qualifications",
        volunteer,
        json={
            "qualification_type": "first_aid",
            "title": "Red Cross First Aid",
            "issuing_body": "Indian Red Cross Society",
            "expires_at": (utcnow() + timedelta(days=365)).isoformat(),
        },
    )
    assert created.status_code == 201, created.text
    qualification = created.json()
    assert qualification["status"] == "pending"

    duplicate = api.post(
        "/volunteer/qualifications",
        volunteer,
        json={"qualification_type": "first_aid", "title": "Another cert"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "QUALIFICATION_PENDING"

    unknown = api.post(
        "/volunteer/qualifications",
        volunteer,
        json={"qualification_type": "astronaut", "title": "Space badge"},
    )
    assert unknown.status_code == 422
    assert unknown.json()["error"]["code"] == "INVALID_QUALIFICATION_TYPE"

    pending = api.get("/admin/qualifications", admin).json()
    assert [q["id"] for q in pending] == [qualification["id"]]

    # Only admins review qualifications; institution reviewers cannot.
    reviewer = api.make_admin("rev-q", role="institution_reviewer", institution_id=None)
    denied = api.post(
        f"/admin/qualifications/{qualification['id']}/review", reviewer, json={"decision": "approve"}
    )
    assert denied.status_code == 403

    approved = api.post(
        f"/admin/qualifications/{qualification['id']}/review",
        admin,
        json={"decision": "approve", "note": "Checked certificate"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert approved.json()["reviewed_by_id"] == admin.id

    again = api.post(
        f"/admin/qualifications/{qualification['id']}/review", admin, json={"decision": "reject"}
    )
    assert again.status_code == 409

    mine = api.get("/volunteer/qualifications", volunteer).json()
    assert mine[0]["status"] == "approved"

    # Profile exposes the verified qualification.
    profile = api.get("/volunteer/profile", volunteer).json()
    assert "first_aid" in profile["approved_qualifications"]

    # An approved qualification past its expiry is swept to expired.
    from app.models.volunteer import VolunteerQualification
    import uuid as _uuid

    row = db.get(VolunteerQualification, _uuid.UUID(qualification["id"]))
    row.expires_at = utcnow() + timedelta(days=1)
    db.commit()
    counts = expire_verifications(db, now=utcnow() + timedelta(days=2))
    db.commit()
    assert counts["qualifications_expired"] == 1
    assert db.get(VolunteerQualification, _uuid.UUID(qualification["id"])).status == QualificationStatus.EXPIRED


def test_verification_expiry_sweep(api, admin, db):
    citizen = api.ready_citizen(admin, "expiring-cit")
    verification = db.scalar(
        select(IdentityVerification).where(IdentityVerification.account_id == __import__("uuid").UUID(citizen.id))
    )
    verification.expires_at = utcnow() - timedelta(minutes=1)
    db.commit()
    counts = expire_verifications(db)
    db.commit()
    assert counts["verifications_expired"] == 1
    db.refresh(verification)
    assert verification.status == VerificationStatus.EXPIRED

    # An expired verification means the citizen must re-verify before creating requests.
    blocked = api.post(
        "/requests",
        citizen,
        json={
            "title": "Need help",
            "description": "Please help me with my grocery shopping this evening.",
            "category_slug": "grocery_household",
            "location": {"latitude": 28.6, "longitude": 77.2},
        },
    )
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "VERIFICATION_REQUIRED"

    # Renewal creates a new application rather than conflicting.
    renewal = api.post("/verifications/me", citizen, json={"document_type": "id_card"})
    assert renewal.status_code == 201
    assert renewal.json()["status"] == "draft"
