"""Authentication, registration, account profile and deletion endpoints.

Two ways to obtain an access token:

* **Email/password (default, ``AUTH_PROVIDER=password``)** — ``POST /auth/register``
  creates the account and returns a token pair; ``POST /auth/login`` starts a new
  session; ``POST /auth/refresh`` rotates the refresh token; ``POST /auth/logout``
  revokes all sessions of the account.
* **Local dev tokens (``AUTH_PROVIDER=local``)** — ``POST /auth/dev/token`` issues a
  token for an arbitrary uid, and ``POST /auth/register`` with that bearer token
  binds an account to the uid (used by development tooling and tests). This
  provider is rejected in production by Settings validation.
"""


from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import (
    CurrentAccount,
    DbSession,
    OptionalClaims,
    rate_limit,
)
from app.core.config import get_settings
from app.core.errors import ForbiddenError, UnprocessableError
from app.core.security import issue_dev_token
from app.models.account import Account, CitizenProfile
from app.models.enums import AccountRole, AccountStatus, VerificationStatus
from app.schemas.auth import (
    AccountDeletionRequest,
    AccountDeletionStatus,
    AuthSessionResponse,
    CitizenProfileRead,
    DevTokenRequest,
    DevTokenResponse,
    LoginRequest,
    MeResponse,
    PermissionsRead,
    ProfileUpdateRequest,
    RefreshRequest,
    RegisterRequest,
    TokenPair,
    VerificationSummaryRead,
)
from app.schemas.common import MessageResponse
from app.services.accounts import (
    cancel_account_deletion,
    get_latest_verification,
    permissions_for,
    register_account,
    register_password_account,
    request_account_deletion,
)
from app.services.assignments import build_volunteer_profile_read
from app.services.audit import record_audit
from app.services.auth import (
    SessionTokens,
    issue_session_tokens,
    login_with_password,
    refresh_session,
    revoke_account_sessions,
)
from app.services.notifications import merged_preferences

router = APIRouter(prefix="/auth", tags=["auth"])


def build_me_response(db: Session, account: Account) -> MeResponse:
    verification = get_latest_verification(db, account.id)
    verification_summary = None
    if verification is not None and verification.status != VerificationStatus.DRAFT:
        verification_summary = VerificationSummaryRead.model_validate(verification)
    elif verification is not None:
        verification_summary = VerificationSummaryRead.model_validate(verification)
    citizen_profile = None
    volunteer_profile = None
    if account.role == AccountRole.CITIZEN:
        profile = db.get(CitizenProfile, account.id)
        if profile is not None:
            citizen_profile = CitizenProfileRead.model_validate(profile)
    elif account.role == AccountRole.VOLUNTEER:
        volunteer_profile = build_volunteer_profile_read(db, account).model_dump(mode="json")
    permissions = permissions_for(db, account)
    return MeResponse(
        account=account,
        verification=verification_summary,
        citizen_profile=citizen_profile,
        volunteer_profile=volunteer_profile,
        permissions=PermissionsRead(**permissions),
        notification_preferences=merged_preferences(account.notification_preferences),
    )


def _token_pair(tokens: SessionTokens) -> TokenPair:
    return TokenPair(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        token_type=tokens.token_type,
        expires_in=tokens.expires_in,
        refresh_expires_in=tokens.refresh_expires_in,
    )


def build_session_response(
    db: Session, account: Account, tokens: SessionTokens | None = None
) -> AuthSessionResponse:
    me = build_me_response(db, account)
    return AuthSessionResponse(**me.model_dump(), tokens=_token_pair(tokens) if tokens else None)


def _deletion_status(account: Account) -> AccountDeletionStatus:
    if account.status == AccountStatus.PENDING_DELETION:
        message = (
            "Your account is scheduled for deletion on "
            f"{account.deletion_scheduled_for.date().isoformat() if account.deletion_scheduled_for else 'a later date'}. "
            "Sign in again before then to cancel."
        )
    elif account.status == AccountStatus.DELETED:
        message = "This account has been deleted."
    else:
        message = "No account deletion is pending."
    return AccountDeletionStatus(
        status=account.status,
        deletion_requested_at=account.deletion_requested_at,
        deletion_scheduled_for=account.deletion_scheduled_for,
        message=message,
    )


# ── Local dev token (AUTH_PROVIDER=local only) ──────────────────
@router.post(
    "/dev/token",
    response_model=DevTokenResponse,
    dependencies=[Depends(rate_limit(30, 60, "auth.dev_token"))],
    summary="Issue a local development token (AUTH_PROVIDER=local only)",
)
def dev_token(payload: DevTokenRequest) -> DevTokenResponse:
    settings = get_settings()
    if not settings.local_mode:
        # Hide the endpoint entirely outside local development/test.
        raise ForbiddenError(
            "Local token issuance is disabled. Use email/password authentication.",
            code="LOCAL_AUTH_DISABLED",
        )
    token, expires_in = issue_dev_token(
        uid=payload.uid.strip(), phone_number=payload.phone_number, email=payload.email
    )
    return DevTokenResponse(access_token=token, expires_in=expires_in)


# ── Registration / sessions ─────────────────────────────────────
@router.post(
    "/register",
    response_model=AuthSessionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(20, 60, "auth.register"))],
    summary="Register a citizen or volunteer account",
)
def register(payload: RegisterRequest, claims: OptionalClaims, db: DbSession) -> AuthSessionResponse:
    settings = get_settings()
    if claims is not None and settings.local_mode:
        # Local dev/test flow: identity (uid, phone, email) comes from the bearer token.
        account = register_account(db, claims, payload)
        return build_session_response(db, account)

    # Email/password flow: the account and its credential are created together.
    if payload.email is None:
        raise UnprocessableError("email is required to register.", code="EMAIL_REQUIRED")
    if not payload.password:
        raise UnprocessableError("password is required to register.", code="PASSWORD_REQUIRED")
    account = register_password_account(
        db, payload, email=str(payload.email), password=payload.password
    )
    tokens = issue_session_tokens(db, account)
    return build_session_response(db, account, tokens)


@router.post(
    "/login",
    response_model=TokenPair,
    dependencies=[Depends(rate_limit(10, 60, "auth.login"))],
    summary="Sign in with email and password",
)
def login(payload: LoginRequest, db: DbSession) -> TokenPair:
    _account, tokens = login_with_password(db, str(payload.email), payload.password)
    return _token_pair(tokens)


@router.post(
    "/refresh",
    response_model=TokenPair,
    dependencies=[Depends(rate_limit(30, 60, "auth.refresh"))],
    summary="Rotate a refresh token for a new token pair",
)
def refresh(payload: RefreshRequest, db: DbSession) -> TokenPair:
    _account, tokens = refresh_session(db, payload.refresh_token)
    return _token_pair(tokens)


@router.get("/me", response_model=MeResponse, summary="Current account, verification and permissions")
def me(account: CurrentAccount, db: DbSession) -> MeResponse:
    return build_me_response(db, account)


@router.patch("/me", response_model=MeResponse, summary="Update basic profile details")
def update_me(
    payload: ProfileUpdateRequest, account: CurrentAccount, db: DbSession
) -> MeResponse:
    fields = payload.model_fields_set
    if "preferred_language" in fields and payload.preferred_language is not None:
        cleaned = payload.preferred_language.strip().lower()
        if len(cleaned) < 2 or not cleaned.replace("-", "").isalpha():
            raise UnprocessableError("preferred_language must be a language code such as 'en' or 'hi'.", code="INVALID_LANGUAGE")
        account.preferred_language = cleaned
    if "full_name" in fields and payload.full_name is not None:
        cleaned = " ".join(payload.full_name.strip().split())
        if len(cleaned) < 2:
            raise UnprocessableError("full_name is too short.", code="INVALID_NAME")
        account.full_name = cleaned
    if account.role == AccountRole.CITIZEN:
        profile = db.get(CitizenProfile, account.id)
        if profile is None:
            profile = CitizenProfile(account_id=account.id)
            db.add(profile)
        if "date_of_birth" in fields:
            profile.date_of_birth = payload.date_of_birth
        if "locality" in fields:
            profile.locality = (payload.locality or "").strip()[:160] or None
        if "city" in fields:
            profile.city = (payload.city or "").strip()[:80] or None
        if "state" in fields:
            profile.state = (payload.state or "").strip()[:80] or None
    elif account.role == AccountRole.VOLUNTEER:
        from app.models.volunteer import VolunteerProfile

        profile = db.get(VolunteerProfile, account.id)
        if profile is not None and "city" in fields:
            profile.city = (payload.city or "").strip()[:80] or None
        if "date_of_birth" in fields and payload.date_of_birth != (profile.date_of_birth if profile else None):
            raise UnprocessableError(
                "Volunteers cannot change their date of birth after registration; contact support.",
                code="DOB_IMMUTABLE",
            )
    db.flush()
    record_audit(
        db, "account.updated", actor=account, entity_type="account", entity_id=account.id,
        details={"fields": sorted(fields)},
    )
    return build_me_response(db, account)


@router.post("/logout", response_model=MessageResponse, summary="Revoke all existing sessions for this account")
def logout(account: CurrentAccount, db: DbSession) -> MessageResponse:
    revoke_account_sessions(db, account, reason="logout")
    record_audit(db, "account.logged_out", actor=account, entity_type="account", entity_id=account.id)
    return MessageResponse(message="Signed out. Please sign in again.", code="LOGGED_OUT")


# ── Account deletion (grace period) ─────────────────────────────
@router.get("/account/deletion", response_model=AccountDeletionStatus)
def deletion_status(account: CurrentAccount) -> AccountDeletionStatus:
    return _deletion_status(account)


@router.post(
    "/account/deletion",
    response_model=AccountDeletionStatus,
    dependencies=[Depends(rate_limit(5, 60, "auth.deletion"))],
)
def request_deletion(
    payload: AccountDeletionRequest, account: CurrentAccount, db: DbSession
) -> AccountDeletionStatus:
    account = request_account_deletion(db, account, payload.reason)
    db.flush()
    return _deletion_status(account)


@router.post("/account/deletion/cancel", response_model=AccountDeletionStatus)
def cancel_deletion(account: CurrentAccount, db: DbSession) -> AccountDeletionStatus:
    account = cancel_account_deletion(db, account)
    db.flush()
    return _deletion_status(account)
