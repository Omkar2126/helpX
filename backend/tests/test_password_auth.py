"""Built-in email/password auth: registration, login, JWT access and rotating refresh tokens."""

from __future__ import annotations

import uuid
from contextlib import contextmanager
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import (
    LocalTokenVerifier,
    hash_password,
    issue_access_token,
    reset_token_verifier_cache,
)
from app.core.time import utcnow
from app.db.session import get_session_factory
from app.models.account import Account
from app.models.auth import RefreshToken
from app.models.enums import AccountRole, AccountStatus
from app.models.safety import AuditLog
from app.services.auth import hash_refresh_token
from tests.conftest import API, HelpXApi

PASSWORD = "Correct-Horse-9!"
ADMIN_PASSWORD = "Admin-Password-9!"


@pytest.fixture
def password_mode(monkeypatch):
    """Run a test with the production-style password provider enabled."""
    settings = get_settings()
    monkeypatch.setattr(settings, "AUTH_PROVIDER", "password")
    reset_token_verifier_cache()
    yield settings
    reset_token_verifier_cache()


@contextmanager
def _db():
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def _bearer(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def _register(api: HelpXApi, email: str, *, password: str = PASSWORD, role: str = "citizen", **extra):
    body = {
        "role": role,
        "full_name": "Asha Password",
        "preferred_language": "en",
        "email": email,
        "password": password,
    }
    body.update(extra)
    return api.post("/auth/register", json=body)


def _register_ok(api: HelpXApi, email: str, **kwargs) -> dict:
    response = _register(api, email, **kwargs)
    assert response.status_code == 201, response.text
    return response.json()


def _login(api: HelpXApi, email: str, password: str = PASSWORD):
    return api.post("/auth/login", json={"email": email, "password": password})


def _create_password_account_in_db(
    *, email: str, password: str, role: AccountRole = AccountRole.ADMIN, phone: str | None = None
) -> uuid.UUID:
    account_id = uuid.uuid4()
    with _db() as session:
        session.add(
            Account(
                id=account_id,
                role=role,
                auth_subject=str(account_id),
                password_hash=hash_password(password),
                full_name="Password Admin",
                phone=phone,
                email=email,
                status=AccountStatus.ACTIVE,
                notification_preferences={},
            )
        )
        session.commit()
    return account_id


def test_password_register_login_me_and_dev_token_disabled(api, password_mode):
    registered = _register_ok(
        api,
        "Asha.Password@Example.COM",
        phone="+919830000001",
        date_of_birth="1994-03-12",
        city="Pune",
    )
    tokens = registered["tokens"]
    assert tokens is not None
    assert tokens["token_type"] == "bearer"
    assert tokens["access_token"]
    assert tokens["refresh_token"]
    assert tokens["expires_in"] == password_mode.ACCESS_TOKEN_TTL_SECONDS
    assert tokens["refresh_expires_in"] == password_mode.REFRESH_TOKEN_TTL_DAYS * 86400
    account = registered["account"]
    assert account["role"] == "citizen"
    assert account["status"] == "active"
    assert account["email"] == "asha.password@example.com"  # stored lower-case
    assert account["phone"] == "+919830000001"
    assert "auth_subject" not in account
    assert "password_hash" not in account

    with _db() as session:
        row = session.get(Account, uuid.UUID(account["id"]))
        assert row is not None
        # Password accounts use their own UUID as the token subject and store only a hash.
        assert row.auth_subject == str(row.id)
        assert row.password_hash is not None
        assert row.password_hash != PASSWORD
        assert row.password_hash.startswith("$2")
        assert PASSWORD not in row.password_hash
        refresh_rows = session.scalars(
            select(RefreshToken).where(RefreshToken.account_id == row.id)
        ).all()
        assert len(refresh_rows) == 1
        assert refresh_rows[0].token_hash == hash_refresh_token(tokens["refresh_token"])
        assert refresh_rows[0].token_hash != tokens["refresh_token"]
        assert refresh_rows[0].revoked_at is None

    # The access token authenticates normal API calls.
    me = api.get("/auth/me", headers=_bearer(tokens))
    assert me.status_code == 200, me.text
    assert me.json()["account"]["id"] == account["id"]
    assert me.json()["account"]["email"] == "asha.password@example.com"
    assert "can_create_request" in me.json()["permissions"]

    # Login by email (case-insensitive) + password issues a fresh token pair.
    login = _login(api, "ASHA.PASSWORD@example.com")
    assert login.status_code == 200, login.text
    pair = login.json()
    assert set(pair) == {"access_token", "refresh_token", "token_type", "expires_in", "refresh_expires_in"}
    assert pair["access_token"] != tokens["access_token"]
    assert pair["refresh_token"] != tokens["refresh_token"]
    me2 = api.get("/auth/me", headers=_bearer(pair))
    assert me2.status_code == 200
    with _db() as session:
        refresh_rows = session.scalars(select(RefreshToken)).all()
        # Login starts a separate token family; the registration pair is still valid.
        assert len(refresh_rows) == 2
        assert len({r.family_id for r in refresh_rows}) == 2

    # The local dev token endpoint is hidden in password mode.
    dev = api.post("/auth/dev/token", json={"uid": "not-allowed"})
    assert dev.status_code == 403
    assert dev.json()["error"]["code"] == "LOCAL_AUTH_DISABLED"


def test_volunteer_password_registration_creates_profile_and_can_login(api, password_mode):
    registered = _register_ok(
        api,
        "vikram.volunteer@example.com",
        role="volunteer",
        full_name="Vikram Volunteer",
        volunteer_type="adult",
        date_of_birth="1992-07-08",
        city="Pune",
        languages=["en", "hi"],
    )
    assert registered["account"]["role"] == "volunteer"
    assert registered["account"]["email"] == "vikram.volunteer@example.com"
    assert registered["account"]["phone"] is None  # phone is optional for password accounts
    assert registered["tokens"] is not None
    profile = registered["volunteer_profile"]
    assert profile["city"] == "Pune"
    assert profile["is_available"] is False

    login = _login(api, "vikram.volunteer@example.com").json()
    me = api.get("/auth/me", headers=_bearer(login))
    assert me.status_code == 200, me.text
    assert me.json()["volunteer_profile"]["city"] == "Pune"
    assert me.json()["permissions"]["can_offer_help"] is False  # unverified


def test_password_registration_validation_and_uniqueness(api, password_mode):
    first = _register_ok(api, "first@example.com", phone="+919830000010")
    assert first["account"]["id"]

    duplicate_email = _register(api, "FIRST@example.com", phone="+919830000011")
    assert duplicate_email.status_code == 409, duplicate_email.text
    assert duplicate_email.json()["error"]["code"] == "EMAIL_IN_USE"

    duplicate_phone = _register(api, "second@example.com", phone="+919830000010")
    assert duplicate_phone.status_code == 409, duplicate_phone.text
    assert duplicate_phone.json()["error"]["code"] == "PHONE_IN_USE"

    missing_email = api.post(
        "/auth/register",
        json={"role": "citizen", "full_name": "No Email", "preferred_language": "en", "password": PASSWORD},
    )
    assert missing_email.status_code == 422
    assert missing_email.json()["error"]["code"] == "EMAIL_REQUIRED"

    missing_password = api.post(
        "/auth/register",
        json={"role": "citizen", "full_name": "No Password", "preferred_language": "en", "email": "nopass@example.com"},
    )
    assert missing_password.status_code == 422
    assert missing_password.json()["error"]["code"] == "PASSWORD_REQUIRED"

    short_password = _register(api, "short@example.com", password="short")
    assert short_password.status_code == 422

    bad_email = _register(api, "not-an-email")
    assert bad_email.status_code == 422

    bad_phone = _register(api, "badphone@example.com", phone="9830000012")
    assert bad_phone.status_code == 422
    assert bad_phone.json()["error"]["code"] == "INVALID_PHONE"

    # bcrypt only accepts up to 72 UTF-8 bytes; a 40-char multi-byte password exceeds it.
    long_multibyte = _register(api, "long@example.com", password="é" * 40)
    assert long_multibyte.status_code == 422
    assert long_multibyte.json()["error"]["code"] == "INVALID_PASSWORD"

    # None of the rejected registrations created an account.
    with _db() as session:
        emails = set(session.scalars(select(Account.email)).all())
        assert emails == {"first@example.com"}


def test_password_login_failures_are_generic_and_rate_limit_safe(api, password_mode):
    _register_ok(api, "login-check@example.com")

    wrong = _login(api, "login-check@example.com", "Wrong-Password-9!")
    assert wrong.status_code == 401
    assert wrong.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert "Bearer" in wrong.headers.get("WWW-Authenticate", "")

    unknown = _login(api, "nobody@example.com", PASSWORD)
    assert unknown.status_code == 401
    assert unknown.json()["error"]["code"] == "INVALID_CREDENTIALS"
    # Same generic message for unknown email and wrong password (no account enumeration).
    assert unknown.json()["error"]["message"] == wrong.json()["error"]["message"]

    missing = api.post("/auth/login", json={"email": "login-check@example.com"})
    assert missing.status_code == 422

    ok = _login(api, "login-check@example.com")
    assert ok.status_code == 200 and ok.json()["access_token"]


def test_refresh_rotation_reuse_detection_and_session_revocation(api, password_mode):
    registered = _register_ok(api, "rotate@example.com")
    access1 = registered["tokens"]["access_token"]
    refresh1 = registered["tokens"]["refresh_token"]

    rotated = api.post("/auth/refresh", json={"refresh_token": refresh1})
    assert rotated.status_code == 200, rotated.text
    pair2 = rotated.json()
    access2, refresh2 = pair2["access_token"], pair2["refresh_token"]
    assert refresh2 != refresh1
    assert access2 != access1

    with _db() as session:
        old = session.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(refresh1))
        )
        new = session.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(refresh2))
        )
        assert old is not None and new is not None
        assert old.family_id == new.family_id
        assert old.revoked_at is not None and old.revoked_reason == "rotated"
        assert old.replaced_by_id == new.id
        assert old.last_used_at is not None
        assert new.revoked_at is None

    # Rotation keeps the new session usable.
    assert api.get("/auth/me", headers=_bearer({"access_token": access2})).status_code == 200

    # Presenting the already-rotated token again is treated as theft.
    reused = api.post("/auth/refresh", json={"refresh_token": refresh1})
    assert reused.status_code == 401, reused.text
    assert reused.json()["error"]["code"] == "REFRESH_TOKEN_REUSED"

    # Every session of the account is now dead: access tokens, the successor
    # refresh token, and the old family.
    for token in (access1, access2):
        denied = api.get("/auth/me", headers=_bearer({"access_token": token}))
        assert denied.status_code == 401, denied.text
        assert denied.json()["error"]["code"] == "TOKEN_REVOKED"
    successor = api.post("/auth/refresh", json={"refresh_token": refresh2})
    assert successor.status_code == 401
    assert successor.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"

    with _db() as session:
        rows = session.scalars(select(RefreshToken)).all()
        assert all(r.revoked_at is not None for r in rows)
        assert all(r.revoked_reason in {"rotated", "compromised"} for r in rows)
        account = session.scalar(select(Account).where(Account.email == "rotate@example.com"))
        assert account is not None and account.tokens_valid_after is not None
        audit = session.scalar(
            select(AuditLog).where(AuditLog.action == "account.refresh_token_reuse_detected")
        )
        assert audit is not None

    # A fresh login after the revocation works and can rotate normally again.
    relogin = _login(api, "rotate@example.com")
    assert relogin.status_code == 200, relogin.text
    pair3 = relogin.json()
    assert api.get("/auth/me", headers=_bearer(pair3)).status_code == 200
    rotated3 = api.post("/auth/refresh", json={"refresh_token": pair3["refresh_token"]})
    assert rotated3.status_code == 200, rotated3.text


def test_refresh_token_invalid_expired_and_logout_revokes_all_sessions(api, password_mode):
    unknown = api.post("/auth/refresh", json={"refresh_token": "x" * 64})
    assert unknown.status_code == 401
    assert unknown.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"

    registered = _register_ok(api, "expire-me@example.com")
    tokens = registered["tokens"]

    # An access token is not a refresh token.
    wrong_kind = api.post("/auth/refresh", json={"refresh_token": tokens["access_token"]})
    assert wrong_kind.status_code == 401
    assert wrong_kind.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"

    # Force the stored refresh token past its expiry.
    with _db() as session:
        row = session.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(tokens["refresh_token"]))
        )
        assert row is not None
        row.expires_at = utcnow() - timedelta(seconds=5)
        session.commit()

    expired = api.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert expired.status_code == 401, expired.text
    assert expired.json()["error"]["code"] == "REFRESH_TOKEN_EXPIRED"
    # Expired tokens stay unusable.
    again = api.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert again.status_code == 401
    assert again.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"

    # A fresh login starts a valid session; logout revokes both token kinds.
    fresh = _login(api, "expire-me@example.com").json()
    assert api.post("/auth/logout", json={}, headers=_bearer(fresh)).status_code == 200
    after_logout_me = api.get("/auth/me", headers=_bearer(fresh))
    assert after_logout_me.status_code == 401
    assert after_logout_me.json()["error"]["code"] == "TOKEN_REVOKED"
    # The still-unexpired registration access token is revoked too.
    assert api.get("/auth/me", headers=_bearer(tokens)).status_code == 401
    after_logout_refresh = api.post("/auth/refresh", json={"refresh_token": fresh["refresh_token"]})
    assert after_logout_refresh.status_code == 401
    assert after_logout_refresh.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"

    # Signing in again works; logging out without a token is rejected.
    assert _login(api, "expire-me@example.com").status_code == 200
    assert api.post("/auth/logout", json={}).status_code == 401


def test_access_token_forgery_wrong_provider_and_expiry(api, password_mode):
    registered = _register_ok(api, "tokens@example.com")
    account_id = registered["account"]["id"]
    tokens = registered["tokens"]

    # Refresh tokens are opaque and cannot be used as bearer credentials.
    bearer_refresh = api.get("/auth/me", headers=_bearer({"access_token": tokens["refresh_token"]}))
    assert bearer_refresh.status_code == 401
    assert bearer_refresh.json()["error"]["code"] == "INVALID_TOKEN"

    # Tampering with the signature is rejected.
    tampered = tokens["access_token"][:-2] + ("aa" if not tokens["access_token"].endswith("aa") else "bb")
    bad_sig = api.get("/auth/me", headers=_bearer({"access_token": tampered}))
    assert bad_sig.status_code == 401
    assert bad_sig.json()["error"]["code"] == "INVALID_TOKEN"

    # A local-dev token signed with the local secret is not an access token.
    local_token, _ = LocalTokenVerifier(password_mode.LOCAL_JWT_SECRET, 3600).issue(account_id)
    local_attempt = api.get("/auth/me", headers=_bearer({"access_token": local_token}))
    assert local_attempt.status_code == 401
    assert local_attempt.json()["error"]["code"] == "INVALID_TOKEN"

    # Expired access tokens report TOKEN_EXPIRED.
    expired_token, _ = issue_access_token(
        account_id,
        auth_time=utcnow() - timedelta(seconds=password_mode.ACCESS_TOKEN_TTL_SECONDS + 30),
    )
    expired = api.get("/auth/me", headers=_bearer({"access_token": expired_token}))
    assert expired.status_code == 401
    assert expired.json()["error"]["code"] == "TOKEN_EXPIRED"

    # Missing/malformed header.
    assert api.get("/auth/me").status_code == 401
    malformed = api.get("/auth/me", headers={"Authorization": "Token abc"})
    assert malformed.status_code == 401
    assert malformed.json()["error"]["code"] == "INVALID_AUTH_HEADER"


def test_pending_deletion_account_can_still_login_and_refresh(api, password_mode):
    registered = _register_ok(api, "leaving@example.com")
    tokens = registered["tokens"]
    deletion = api.post(
        "/auth/account/deletion",
        headers=_bearer(tokens),
        json={"confirm": True, "reason": "Moving abroad and no longer need the account."},
    )
    assert deletion.status_code == 200, deletion.text
    assert deletion.json()["status"] == "pending_deletion"

    # Grace-period accounts may sign in to cancel deletion.
    login = _login(api, "leaving@example.com")
    assert login.status_code == 200, login.text
    pair = login.json()
    refreshed = api.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200, refreshed.text
    cancelled = api.post("/auth/account/deletion/cancel", headers=_bearer(refreshed.json()))
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "active"
    assert api.get("/auth/me", headers=_bearer(pair)).status_code == 200


def test_admin_suspend_blocks_login_and_revokes_sessions_then_restore_works(api, password_mode):
    _create_password_account_in_db(
        email="admin.auth@example.com", password=ADMIN_PASSWORD, phone="+919830000020"
    )
    admin_login = _login(api, "admin.auth@example.com", ADMIN_PASSWORD)
    assert admin_login.status_code == 200, admin_login.text
    admin_tokens = admin_login.json()

    registered = _register_ok(api, "suspend-me@example.com")
    target_id = registered["account"]["id"]
    target_tokens = registered["tokens"]
    assert api.get("/auth/me", headers=_bearer(target_tokens)).status_code == 200

    suspended = api.post(
        f"/admin/accounts/{target_id}/suspend",
        headers=_bearer(admin_tokens),
        json={"reason": "Credible safety complaint under investigation"},
    )
    assert suspended.status_code == 200, suspended.text
    assert suspended.json()["status"] == "suspended"

    # Existing access tokens are refused immediately (403 while suspended) and
    # the refresh token is revoked.
    me = api.get("/auth/me", headers=_bearer(target_tokens))
    assert me.status_code == 403
    assert me.json()["error"]["code"] == "ACCOUNT_SUSPENDED"
    refresh = api.post("/auth/refresh", json={"refresh_token": target_tokens["refresh_token"]})
    assert refresh.status_code == 401
    assert refresh.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"

    # Login is refused while suspended (for the right password).
    blocked = _login(api, "suspend-me@example.com")
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "ACCOUNT_SUSPENDED"

    restored = api.post(
        f"/admin/accounts/{target_id}/restore",
        headers=_bearer(admin_tokens),
        json={"reason": "Investigation complete"},
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["status"] == "active"

    # The pre-suspension access token stays revoked after restoration.
    old_access = api.get("/auth/me", headers=_bearer(target_tokens))
    assert old_access.status_code == 401
    assert old_access.json()["error"]["code"] == "TOKEN_REVOKED"

    login_again = _login(api, "suspend-me@example.com")
    assert login_again.status_code == 200, login_again.text
    assert api.get("/auth/me", headers=_bearer(login_again.json())).status_code == 200


def test_password_account_purge_clears_credentials_and_refresh_tokens(api, password_mode):
    from app.services.accounts import purge_due_accounts

    registered = _register_ok(api, "purge-me@example.com", phone="+919830000030")
    tokens = registered["tokens"]
    account_id = uuid.UUID(registered["account"]["id"])
    deletion = api.post(
        "/auth/account/deletion",
        headers=_bearer(tokens),
        json={"confirm": True, "reason": "Please delete my account and data."},
    )
    assert deletion.status_code == 200, deletion.text

    # Bring the scheduled purge forward and run the maintenance job.
    with _db() as session:
        account = session.get(Account, account_id)
        account.deletion_scheduled_for = utcnow() - timedelta(seconds=1)
        session.commit()
    with _db() as session:
        assert purge_due_accounts(session) >= 1
        session.commit()

    with _db() as session:
        account = session.get(Account, account_id)
        assert account.status == AccountStatus.DELETED
        assert account.email is None
        assert account.phone is None
        assert account.password_hash is None
        assert account.auth_subject == f"deleted:{account_id}"
        assert session.scalars(
            select(RefreshToken).where(RefreshToken.account_id == account_id)
        ).all() == []

    # The deleted email can be reused by a new registration, and old tokens fail.
    assert _login(api, "purge-me@example.com").status_code == 401
    assert api.get("/auth/me", headers=_bearer(tokens)).status_code == 401
    recreated = _register_ok(api, "purge-me@example.com")
    assert recreated["account"]["id"] != str(account_id)


def test_websocket_accepts_password_access_token_and_rejects_bad_tokens(api, password_mode):
    registered = _register_ok(api, "socket@example.com")
    tokens = registered["tokens"]
    with api.client.websocket_connect(f"{API}/ws?token={tokens['access_token']}") as websocket:
        connected = websocket.receive_json()
        assert connected["type"] == "connected"
        assert connected["account_id"] == registered["account"]["id"]
        websocket.send_json({"type": "ping"})
        assert websocket.receive_json()["type"] == "pong"

    from starlette.websockets import WebSocketDisconnect as StarletteWSDisconnect

    with pytest.raises(StarletteWSDisconnect) as excinfo:
        with api.client.websocket_connect(f"{API}/ws?token=not-a-token") as websocket:
            websocket.receive_json()
    assert excinfo.value.code == 4401
