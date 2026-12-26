"""Password hashing and JWT signing/verification primitives.

Two HS256 token flavours exist, both backend-issued:

* **Access tokens** (``AUTH_PROVIDER=password``, the default and production mode):
  issued by ``POST /api/v1/auth/login`` and ``POST /api/v1/auth/refresh`` after
  email/password authentication. Signed with ``JWT_SECRET``.
* **Local dev tokens** (``AUTH_PROVIDER=local``, never allowed in production):
  issued by ``POST /api/v1/auth/dev/token`` for development and tests. Signed
  with ``LOCAL_JWT_SECRET`` and a different issuer/audience so the two can
  never be confused.

Long-lived refresh tokens are opaque random strings; only their SHA-256 hash is
persisted (see ``app.services.auth``).
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any

import bcrypt
import jwt

from app.core.config import Settings, get_settings
from app.core.errors import UnauthorizedError

logger = logging.getLogger(__name__)

JWT_ISSUER = "helpx"
JWT_AUDIENCE = "helpx-api"
LOCAL_JWT_ISSUER = "helpx-local"
LOCAL_JWT_AUDIENCE = "helpx-local-clients"

# bcrypt only considers the first 72 bytes of a password.
BCRYPT_MAX_PASSWORD_BYTES = 72

# Pre-computed hash checked when no account matches, so failed logins take
# roughly the same time whether or not the email exists.
_DUMMY_PASSWORD_HASH = bcrypt.hashpw(b"helpx-dummy-password-for-timing", bcrypt.gensalt(rounds=10))


# ── Passwords ──────────────────────────────────────────────────
def hash_password(password: str, *, rounds: int | None = None) -> str:
    """Hash a password with bcrypt. Raises ValueError if it exceeds bcrypt's 72-byte limit."""
    raw = password.encode("utf-8")
    if len(raw) > BCRYPT_MAX_PASSWORD_BYTES:
        raise ValueError("Password must be at most 72 UTF-8 bytes.")
    cost = rounds if rounds is not None else get_settings().BCRYPT_ROUNDS
    return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=cost)).decode("ascii")


def verify_password(password: str, password_hash: str | None) -> bool:
    """Constant-time-ish bcrypt check. A missing/malformed hash always fails."""
    raw = password.encode("utf-8")
    if len(raw) > BCRYPT_MAX_PASSWORD_BYTES:
        return False
    if not password_hash:
        # Burn comparable time so unknown emails cannot be distinguished by timing.
        bcrypt.checkpw(raw, _DUMMY_PASSWORD_HASH)
        return False
    try:
        return bcrypt.checkpw(raw, password_hash.encode("ascii"))
    except ValueError:
        bcrypt.checkpw(raw, _DUMMY_PASSWORD_HASH)
        return False


# ── Token claims ───────────────────────────────────────────────
@dataclass(frozen=True)
class TokenClaims:
    uid: str
    phone: str | None
    email: str | None
    auth_time: datetime
    expires_at: datetime
    provider: str


def _from_unix(value: Any, fallback: datetime | None = None) -> datetime:
    if value is None:
        return fallback or datetime.now(timezone.utc)
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    # Tokens carry sub-second auth_time precision so token revocation can be
    # tested deterministically without 1-second races.
    return datetime.fromtimestamp(float(value), tz=timezone.utc)


class TokenVerifier:
    provider: str = "base"

    def verify(self, token: str) -> TokenClaims:
        raise NotImplementedError


class _Hs256TokenVerifier(TokenVerifier):
    issuer: str = ""
    audience: str = ""
    token_type: str = "access"

    def __init__(self, secret: str, ttl_seconds: int) -> None:
        self.secret = secret
        self.ttl_seconds = ttl_seconds

    def issue(
        self,
        subject: str,
        *,
        phone_number: str | None = None,
        email: str | None = None,
        auth_time: datetime | None = None,
    ) -> tuple[str, int]:
        now = auth_time or datetime.now(timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        expires = now + timedelta(seconds=self.ttl_seconds)
        now_ts = now.timestamp()
        payload: dict[str, Any] = {
            "iss": self.issuer,
            "aud": self.audience,
            "sub": subject,
            "uid": subject,
            "token_type": self.token_type,
            "jti": uuid.uuid4().hex,
            "auth_time": now_ts,
            "iat": now_ts,
            "exp": int(expires.timestamp()),
        }
        if phone_number:
            payload["phone_number"] = phone_number
        if email:
            payload["email"] = email
        token = jwt.encode(payload, self.secret, algorithm="HS256")
        if isinstance(token, bytes):  # PyJWT < 2 compatibility
            token = token.decode("utf-8")
        return token, self.ttl_seconds

    def verify(self, token: str) -> TokenClaims:
        try:
            payload = jwt.decode(
                token,
                self.secret,
                algorithms=["HS256"],
                audience=self.audience,
                issuer=self.issuer,
                options={"require": ["exp", "iat", "sub", "iss", "aud", "auth_time", "token_type"]},
            )
        except jwt.ExpiredSignatureError as exc:
            raise UnauthorizedError("Authentication token has expired.", code="TOKEN_EXPIRED") from exc
        except jwt.PyJWTError as exc:
            raise UnauthorizedError("Invalid authentication token.", code="INVALID_TOKEN") from exc
        if payload.get("token_type") != self.token_type:
            raise UnauthorizedError("Invalid authentication token.", code="INVALID_TOKEN")
        auth_time = _from_unix(payload.get("auth_time"))
        expires_at = _from_unix(payload.get("exp"), fallback=auth_time + timedelta(hours=1))
        # A token with an auth_time in the future is malformed.
        if auth_time > datetime.now(timezone.utc) + timedelta(minutes=5):
            raise UnauthorizedError("Invalid authentication token.", code="INVALID_TOKEN")
        return TokenClaims(
            uid=str(payload["sub"]),
            phone=payload.get("phone_number"),
            email=payload.get("email"),
            auth_time=auth_time,
            expires_at=expires_at,
            provider=self.provider,
        )


class AccessTokenVerifier(_Hs256TokenVerifier):
    """Verifies short-lived access tokens issued after password authentication."""

    provider = "password"
    issuer = JWT_ISSUER
    audience = JWT_AUDIENCE
    token_type = "access"


class LocalTokenVerifier(_Hs256TokenVerifier):
    """Development/test token flavour (``AUTH_PROVIDER=local`` only)."""

    provider = "local"
    issuer = LOCAL_JWT_ISSUER
    audience = LOCAL_JWT_AUDIENCE
    token_type = "access"


@lru_cache(maxsize=8)
def _build_verifier(
    provider: str,
    local_secret: str,
    local_ttl: int,
    jwt_secret: str,
    access_ttl: int,
) -> TokenVerifier:
    # All arguments are part of the cache key so settings changes invalidate.
    if provider == "local":
        return LocalTokenVerifier(local_secret, local_ttl)
    return AccessTokenVerifier(jwt_secret, access_ttl)


def get_token_verifier() -> TokenVerifier:
    settings = get_settings()
    return _build_verifier(
        settings.AUTH_PROVIDER,
        settings.LOCAL_JWT_SECRET,
        settings.LOCAL_JWT_TTL_SECONDS,
        settings.JWT_SECRET,
        settings.ACCESS_TOKEN_TTL_SECONDS,
    )


def reset_token_verifier_cache() -> None:
    _build_verifier.cache_clear()


def issue_access_token(
    subject: str,
    *,
    phone_number: str | None = None,
    email: str | None = None,
    auth_time: datetime | None = None,
) -> tuple[str, int]:
    """Issue a backend access token (works regardless of AUTH_PROVIDER; used after password login)."""
    settings = get_settings()
    verifier = AccessTokenVerifier(settings.JWT_SECRET, settings.ACCESS_TOKEN_TTL_SECONDS)
    return verifier.issue(subject, phone_number=phone_number, email=email, auth_time=auth_time)


def issue_dev_token(uid: str, phone_number: str | None = None, email: str | None = None) -> tuple[str, int]:
    """Issue a local token. Callers must verify the environment allows it."""
    verifier = get_token_verifier()
    if not isinstance(verifier, LocalTokenVerifier):
        raise UnauthorizedError("Local token issuance is disabled.", code="LOCAL_AUTH_DISABLED")
    return verifier.issue(uid, phone_number=phone_number, email=email)


def bearer_token_from_header(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise UnauthorizedError("Authorization header must be 'Bearer <token>'.", code="INVALID_AUTH_HEADER")
    return parts[1].strip()
