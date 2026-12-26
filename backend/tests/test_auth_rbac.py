"""Authentication, token lifecycle, account deletion and RBAC."""

from __future__ import annotations

from datetime import timedelta

from app.core.security import issue_dev_token
from app.core.time import utcnow
from app.services.accounts import purge_due_accounts
from tests.conftest import API


def test_dev_token_endpoint_and_auth_required(api):
    token_response = api.client.post(
        f"{API}/auth/dev/token", json={"uid": "dev-user-1", "phone_number": "+919900011111"}
    )
    assert token_response.status_code == 200
    token = token_response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = api.client.get(f"{API}/auth/me", headers=headers)
    assert me.status_code == 401
    assert me.json()["error"]["code"] == "ACCOUNT_NOT_REGISTERED"

    register = api.client.post(
        f"{API}/auth/register",
        headers=headers,
        json={"role": "citizen", "full_name": "Dev User", "city": "Pune"},
    )
    assert register.status_code == 201, register.text
    body = register.json()
    assert body["account"]["role"] == "citizen"
    assert body["permissions"]["is_verified"] is False
    assert body["permissions"]["can_create_request"] is False

    me = api.client.get(f"{API}/auth/me", headers=headers).json()
    assert me["account"]["full_name"] == "Dev User"


def test_protected_routes_reject_missing_or_garbage_tokens(client):
    missing = client.get(f"{API}/auth/me")
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "AUTH_REQUIRED"
    assert missing.headers.get("www-authenticate") == "Bearer"

    garbage = client.get(f"{API}/auth/me", headers={"Authorization": "Bearer not-a-real-token"})
    assert garbage.status_code == 401
    assert garbage.json()["error"]["code"] == "INVALID_TOKEN"

    malformed = client.get(f"{API}/auth/me", headers={"Authorization": "Token abc"})
    assert malformed.status_code == 401
    assert malformed.json()["error"]["code"] == "INVALID_AUTH_HEADER"


def test_register_requires_verified_phone(api):
    token, _ = issue_dev_token(uid="no-phone-user")
    response = api.client.post(
        f"{API}/auth/register",
        headers={"Authorization": f"Bearer {token}"},
        json={"role": "citizen", "full_name": "No Phone"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "PHONE_REQUIRED"


def test_register_is_role_locked_and_duplicate_phone_conflicts(api):
    citizen = api.register_citizen("role-lock", phone="+919999900001")
    # Re-registering the same identity with the same role is idempotent.
    again = api.post("/auth/register", citizen, json={"role": "citizen", "full_name": "Someone Else"})
    assert again.status_code == 201
    assert again.json()["account"]["id"] == citizen.id

    # Trying to register the same identity as a volunteer is rejected.
    mismatch = api.post(
        "/auth/register",
        citizen,
        json={
            "role": "volunteer",
            "full_name": "Asha Citizen",
            "volunteer_type": "adult",
            "date_of_birth": "1990-01-01",
        },
    )
    assert mismatch.status_code == 403
    assert mismatch.json()["error"]["code"] == "ROLE_MISMATCH"

    # A different identity cannot reuse the same phone number.
    other_headers = api.headers("different-uid", "+919999900001")
    duplicate = api.client.post(
        f"{API}/auth/register",
        headers=other_headers,
        json={"role": "citizen", "full_name": "Duplicate Phone"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "PHONE_IN_USE"


def test_logout_revokes_existing_tokens_and_new_token_works(api):
    citizen = api.register_citizen("logout-user")
    assert api.get("/auth/me", citizen).status_code == 200

    logout = api.post("/auth/logout", citizen)
    assert logout.status_code == 200
    assert logout.json()["code"] == "LOGGED_OUT"

    revoked = api.get("/auth/me", citizen)
    assert revoked.status_code == 401
    assert revoked.json()["error"]["code"] == "TOKEN_REVOKED"

    fresh_headers = api.headers(citizen.uid, citizen.phone)
    fresh = api.client.get(f"{API}/auth/me", headers=fresh_headers)
    assert fresh.status_code == 200


def test_account_deletion_flow_and_purge(api, admin, db):
    citizen = api.ready_citizen(admin, "delete-me")

    bad = api.post("/auth/account/deletion", citizen, json={"confirm": False})
    assert bad.status_code == 422

    requested = api.post(
        "/auth/account/deletion", citizen, json={"confirm": True, "reason": "Moving abroad"}
    )
    assert requested.status_code == 200
    status_body = requested.json()
    assert status_body["status"] == "pending_deletion"
    assert status_body["deletion_scheduled_for"] is not None

    # Normal app access is blocked while deletion is pending...
    blocked = api.get("/requests", citizen)
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "ACCOUNT_PENDING_DELETION"
    # ...but the auth endpoints still work so the user can change their mind.
    assert api.get("/auth/me", citizen).status_code == 200
    assert api.get("/auth/account/deletion", citizen).json()["status"] == "pending_deletion"

    # Cancelling restores full access.
    cancelled = api.post("/auth/account/deletion/cancel", citizen)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "active"
    assert api.get("/requests", citizen).status_code == 200

    # Request again and let the grace period elapse.
    assert api.post("/auth/account/deletion", citizen, json={"confirm": True}).status_code == 200
    db.expire_all()
    purged = purge_due_accounts(db, now=utcnow() + timedelta(days=30))
    db.commit()
    assert purged == 1

    account_row = api.get(f"/admin/accounts/{citizen.id}", admin).json()
    assert account_row["status"] == "deleted"
    assert account_row["full_name"] == "Deleted user"
    assert account_row["phone"] is None

    after_purge = api.get("/auth/me", citizen)
    assert after_purge.status_code == 401


def test_citizen_with_active_request_cannot_delete_account(api, citizen):
    api.create_request(citizen)
    response = api.post("/auth/account/deletion", citizen, json={"confirm": True})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ACTIVE_REQUEST_EXISTS"


def test_suspension_blocks_access_and_restore_lifts_it(api, admin, citizen):
    suspended = api.post(
        f"/admin/accounts/{citizen.id}/suspend",
        admin,
        json={"reason": "Repeated spam requests", "suspend_for_hours": 24},
    )
    assert suspended.status_code == 200, suspended.text
    assert suspended.json()["status"] == "suspended"

    blocked = api.get("/auth/me", citizen)
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "ACCOUNT_SUSPENDED"

    restored = api.post(
        f"/admin/accounts/{citizen.id}/restore", admin, json={"reason": "Appeal accepted"}
    )
    assert restored.status_code == 200
    assert restored.json()["status"] == "active"
    # Suspension revokes existing sessions; a fresh sign-in succeeds immediately.
    assert api.get("/auth/me", citizen).status_code == 401
    fresh = api.headers(citizen.uid, citizen.phone)
    me = api.client.get(f"{API}/auth/me", headers=fresh)
    assert me.status_code == 200
    assert me.json()["account"]["status"] == "active"


def test_expired_temporary_suspension_auto_restores(api, admin, db):
    citizen = api.ready_citizen(admin, "temp-suspended")
    response = api.post(
        f"/admin/accounts/{citizen.id}/suspend",
        admin,
        json={"reason": "Cooling off period", "suspend_for_hours": 1},
    )
    assert response.status_code == 200

    from app.models.account import Account

    account = db.get(Account, __import__("uuid").UUID(citizen.id))
    account.suspended_at = utcnow() - timedelta(hours=3)
    account.suspended_until = utcnow() - timedelta(hours=2)
    db.commit()

    # A fresh sign-in lazily lifts the elapsed temporary suspension.
    fresh_headers = api.headers(citizen.uid, citizen.phone)
    me = api.client.get(f"{API}/auth/me", headers=fresh_headers)
    assert me.status_code == 200
    assert me.json()["account"]["status"] == "active"


def test_rbac_prevents_cross_role_access(api, admin, citizen, volunteer):
    reviewer = api.make_admin("reviewer-1", role="institution_reviewer", institution_id=None)

    # Citizens cannot use volunteer endpoints.
    for method, path in [
        ("get", "/volunteer/profile"),
        ("get", "/volunteer/tasks"),
        ("get", "/volunteer/requests/nearby"),
    ]:
        response = getattr(api, method)(path, citizen)
        assert response.status_code == 403, (path, response.text)
        assert response.json()["error"]["code"] == "ROLE_FORBIDDEN"

    # Volunteers cannot create requests (role check happens before verification).
    response = api.post(
        "/requests",
        volunteer,
        json={
            "title": "Should fail",
            "description": "Volunteers should not create help requests.",
            "category_slug": "daily_assistance",
            "location": {"latitude": 28.6, "longitude": 77.2},
        },
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ROLE_FORBIDDEN"

    # Volunteers cannot use citizen-only endpoints.
    assert api.get("/requests", volunteer).status_code == 403
    assert api.post("/sos", volunteer, json={
        "category": "other", "latitude": 28.6, "longitude": 77.2, "consent_given": True
    }).status_code == 403

    # Non-admins cannot access admin endpoints.
    for actor in (citizen, volunteer, reviewer):
        response = api.get("/admin/dashboard", actor)
        assert response.status_code == 403, (actor.role, response.text)
        assert response.json()["error"]["code"] == "ROLE_FORBIDDEN"

    # Admin-only actions reject institution reviewers too.
    response = api.get("/admin/settings", reviewer)
    assert response.status_code == 403


def test_unverified_citizen_cannot_create_requests(api, admin):
    citizen = api.register_citizen("unverified-cit")
    response = api.post(
        "/requests",
        citizen,
        json={
            "title": "Need groceries",
            "description": "Please help me pick up groceries from the market.",
            "category_slug": "grocery_household",
            "location": {"latitude": 28.6139, "longitude": 77.2090},
        },
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "VERIFICATION_REQUIRED"


def test_unverified_volunteer_cannot_browse_feed(api, admin):
    volunteer = api.register_volunteer("unverified-vol")
    response = api.get("/volunteer/requests/nearby", volunteer)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "VERIFICATION_REQUIRED"


def test_profile_update(api, admin, citizen):
    updated = api.patch("/auth/me", citizen, json={"preferred_language": "hi", "city": "Mumbai"})
    assert updated.status_code == 200, updated.text
    assert updated.json()["account"]["preferred_language"] == "hi"
    assert updated.json()["citizen_profile"]["city"] == "Mumbai"

    bad_language = api.patch("/auth/me", citizen, json={"preferred_language": "123"})
    assert bad_language.status_code == 422
    bad_name = api.patch("/auth/me", citizen, json={"full_name": "X"})
    assert bad_name.status_code == 422
