"""Email/password authentication and rotating refresh-token sessions.

* Access tokens are short-lived HS256 JWTs (see ``app.core.security``).
* Refresh tokens are opaque 384-bit random strings. Only their SHA-256 hash is
  stored (``refresh_tokens.token_hash``), so a database leak cannot be replayed.
* Every refresh rotates the token: the old row is marked ``rotated`` and linked
  to its successor in the same ``family_id``.
* Replaying an already-rotated (or a previously reused) token is treated as
  theft: the whole token family and every session of the account are revoked
  immediately (``Account.tokens_valid_after`` invalidates outstanding access
  tokens as well) and the caller gets ``401 REFRESH_TOKEN_REUSED``.
* Logout / suspension / deletion revoke all refresh tokens of the account and
  bump ``tokens_valid_after``.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import issue_access_token, verify_password
from app.core.time import utcnow
from app.models.account import Account
from app.models.auth import RefreshToken
from app.models.enums import AccountStatus
from app.services.audit import record_audit

# Revocation reasons that mean "this token was already rotated/consumed".
_REUSE_REASONS = {"rotated", "reuse"}
# When reuse is detected, newly-issued descendants are revoked as ``compromised``
# (not ``reuse``) so only a replay of an already-rotated token keeps flagging reuse.


@dataclass(frozen=True)
class SessionTokens:
    access_token: str
    refresh_token: str
    token_type: str
    expires_in: int
    refresh_expires_in: int
    refresh_token_id: uuid.UUID
    refresh_expires_at: datetime


def hash_refresh_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _suspended_error(account: Account) -> ForbiddenError:
    return ForbiddenError(
        "Your account is suspended."
        + (f" Reason: {account.suspended_reason}" if account.suspended_reason else ""),
        code="ACCOUNT_SUSPENDED",
        details={
            "suspended_until": account.suspended_until.isoformat() if account.suspended_until else None,
            "reason": account.suspended_reason,
        },
    )


def _lift_elapsed_suspension(db: Session, account: Account, now: datetime) -> None:
    """Lazily restore an account whose temporary suspension has already elapsed."""
    if (
        account.status == AccountStatus.SUSPENDED
        and account.suspended_until is not None
        and account.suspended_until <= now
    ):
        from app.services.admin import restore_expired_suspensions

        restore_expired_suspensions(db, now=now)
        db.refresh(account)


def issue_session_tokens(
    db: Session,
    account: Account,
    *,
    now: datetime | None = None,
    family_id: uuid.UUID | None = None,
) -> SessionTokens:
    """Mint an access token + a new refresh token row (not committed; caller flushes/commits)."""
    settings = get_settings()
    now = now or utcnow()
    access_token, expires_in = issue_access_token(
        account.auth_subject,
        phone_number=account.phone,
        email=account.email,
        auth_time=now,
    )
    raw_refresh = secrets.token_urlsafe(48)
    expires_at = now + timedelta(days=settings.REFRESH_TOKEN_TTL_DAYS)
    row = RefreshToken(
        id=uuid.uuid4(),
        account_id=account.id,
        family_id=family_id or uuid.uuid4(),
        token_hash=hash_refresh_token(raw_refresh),
        expires_at=expires_at,
    )
    db.add(row)
    db.flush()
    return SessionTokens(
        access_token=access_token,
        refresh_token=raw_refresh,
        token_type="bearer",
        expires_in=expires_in,
        refresh_expires_in=int((expires_at - now).total_seconds()),
        refresh_token_id=row.id,
        refresh_expires_at=expires_at,
    )


def _revoke_refresh_rows(
    db: Session,
    *,
    now: datetime,
    reason: str,
    family_id: uuid.UUID | None = None,
    account_id: uuid.UUID | None = None,
) -> None:
    stmt = update(RefreshToken).where(RefreshToken.revoked_at.is_(None))
    if family_id is not None:
        stmt = stmt.where(RefreshToken.family_id == family_id)
    if account_id is not None:
        stmt = stmt.where(RefreshToken.account_id == account_id)
    db.execute(stmt.values(revoked_at=now, revoked_reason=reason))


def revoke_account_sessions(db: Session, account: Account, *, now: datetime | None = None, reason: str = "logout") -> None:
    """Invalidate every access token (via tokens_valid_after) and all refresh tokens of an account."""
    now = now or utcnow()
    account.tokens_valid_after = now
    _revoke_refresh_rows(db, now=now, reason=reason, account_id=account.id)
    db.flush()


def revoke_account_refresh_tokens(db: Session, account_id: uuid.UUID, *, now: datetime | None = None, reason: str = "suspended") -> None:
    """Revoke all refresh tokens for an account without touching tokens_valid_after."""
    _revoke_refresh_rows(db, now=now or utcnow(), reason=reason, account_id=account_id)


def login_with_password(db: Session, email: str, password: str, *, now: datetime | None = None) -> tuple[Account, SessionTokens]:
    """Authenticate with email + password and start a new refresh-token family."""
    now = now or utcnow()
    clean_email = email.strip().lower()
    account = db.scalar(select(Account).where(Account.email == clean_email))
    # verify_password always runs bcrypt (also for unknown emails / missing hashes)
    # so response timing does not reveal whether the email exists.
    password_ok = verify_password(password, account.password_hash if account is not None else None)
    if account is None or not password_ok or account.password_hash is None:
        raise UnauthorizedError("Invalid email or password.", code="INVALID_CREDENTIALS")
    if account.status == AccountStatus.DELETED:
        raise UnauthorizedError("Invalid email or password.", code="INVALID_CREDENTIALS")

    _lift_elapsed_suspension(db, account, now)
    if account.status == AccountStatus.SUSPENDED:
        raise _suspended_error(account)

    account.last_seen_at = now
    tokens = issue_session_tokens(db, account, now=now)
    record_audit(
        db,
        "account.logged_in",
        actor=account,
        entity_type="account",
        entity_id=account.id,
        details={"method": "password"},
    )
    return account, tokens


def refresh_session(db: Session, raw_refresh_token: str, *, now: datetime | None = None) -> tuple[Account, SessionTokens]:
    """Rotate a refresh token, detecting reuse of already-rotated/consumed tokens."""
    now = now or utcnow()
    token_hash = hash_refresh_token(raw_refresh_token)
    row = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
    )
    if row is None:
        raise UnauthorizedError("Refresh token is invalid.", code="INVALID_REFRESH_TOKEN")

    account = db.get(Account, row.account_id)

    if row.revoked_at is not None:
        if row.revoked_reason in _REUSE_REASONS:
            # A rotated token was presented again: assume theft. Revoke the whole
            # family AND every session of the account, then persist that before
            # surfacing the 401 (the request transaction would otherwise roll back).
            _revoke_refresh_rows(db, now=now, reason="compromised", family_id=row.family_id)
            if account is not None:
                account.tokens_valid_after = now
                _revoke_refresh_rows(db, now=now, reason="compromised", account_id=account.id)
                record_audit(
                    db,
                    "account.refresh_token_reuse_detected",
                    actor_role="system",
                    entity_type="account",
                    entity_id=account.id,
                    details={"family_id": str(row.family_id)},
                )
            db.commit()
            raise UnauthorizedError(
                "Refresh token reuse detected. All sessions have been revoked; please sign in again.",
                code="REFRESH_TOKEN_REUSED",
            )
        # Logout / suspension / expiry / prior reuse already invalidated this token.
        raise UnauthorizedError(
            "Refresh token is no longer valid. Please sign in again.",
            code="INVALID_REFRESH_TOKEN",
        )

    if row.expires_at <= now:
        row.revoked_at = now
        row.revoked_reason = "expired"
        db.commit()
        raise UnauthorizedError(
            "Refresh token has expired. Please sign in again.", code="REFRESH_TOKEN_EXPIRED"
        )

    if account is None or account.status == AccountStatus.DELETED:
        row.revoked_at = now
        row.revoked_reason = "logout"
        db.commit()
        raise UnauthorizedError("Refresh token is no longer valid.", code="INVALID_REFRESH_TOKEN")

    _lift_elapsed_suspension(db, account, now)
    if account.status == AccountStatus.SUSPENDED:
        raise _suspended_error(account)

    tokens = issue_session_tokens(db, account, now=now, family_id=row.family_id)
    row.revoked_at = now
    row.revoked_reason = "rotated"
    row.replaced_by_id = tokens.refresh_token_id
    row.last_used_at = now
    db.flush()
    return account, tokens
