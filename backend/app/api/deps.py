"""FastAPI dependencies: DB session, authentication, role gates, pagination, rate limits."""


from dataclasses import dataclass
from typing import Annotated, Callable

from fastapi import Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.context import client_ip_ctx
from app.core.errors import ForbiddenError, RateLimitError, UnauthorizedError
from app.core.rate_limit import check_rate_limit
from app.core.security import TokenClaims, bearer_token_from_header, get_token_verifier
from app.core.time import utcnow
from app.db.session import get_db
from app.models.account import Account
from app.models.enums import AccountRole, AccountStatus

DbSession = Annotated[Session, Depends(get_db)]


# ── Authentication ──────────────────────────────────────────────
def _claims_from_request(request: Request) -> TokenClaims | None:
    cached = getattr(request.state, "token_claims", None)
    if cached is not None:
        return cached
    token = bearer_token_from_header(request.headers.get("authorization"))
    if token is None:
        return None
    claims = get_token_verifier().verify(token)
    request.state.token_claims = claims
    request.state.access_token = token
    return claims


def get_optional_principal(request: Request) -> TokenClaims | None:
    """Return verified token claims if an Authorization header is present.

    A malformed or expired header is rejected (401) rather than silently treated
    as anonymous, so clients notice broken sessions immediately.
    """
    return _claims_from_request(request)


def get_current_principal(request: Request) -> TokenClaims:
    claims = _claims_from_request(request)
    if claims is None:
        raise UnauthorizedError("Authentication is required.", code="AUTH_REQUIRED")
    return claims


CurrentClaims = Annotated[TokenClaims, Depends(get_current_principal)]
OptionalClaims = Annotated[TokenClaims | None, Depends(get_optional_principal)]


def _load_account(db: Session, claims: TokenClaims, *, allow_pending_deletion: bool) -> Account:
    account = db.scalar(select(Account).where(Account.auth_subject == claims.uid))
    if account is None:
        raise UnauthorizedError(
            "No HelpX account is linked to this identity. Complete registration first.",
            code="ACCOUNT_NOT_REGISTERED",
        )
    if account.status == AccountStatus.DELETED:
        raise UnauthorizedError("This account no longer exists.", code="ACCOUNT_DELETED")
    if account.status == AccountStatus.SUSPENDED:
        if account.suspended_until is not None and account.suspended_until <= utcnow():
            # Temporary suspension elapsed; the next request lifts it lazily.
            from app.services.admin import restore_expired_suspensions

            restore_expired_suspensions(db, now=utcnow())
            db.refresh(account)
        else:
            raise ForbiddenError(
                "Your account is suspended."
                + (f" Reason: {account.suspended_reason}" if account.suspended_reason else ""),
                code="ACCOUNT_SUSPENDED",
                details={
                    "suspended_until": account.suspended_until.isoformat() if account.suspended_until else None,
                    "reason": account.suspended_reason,
                },
            )
    if account.status == AccountStatus.PENDING_DELETION and not allow_pending_deletion:
        raise ForbiddenError(
            "Your account is scheduled for deletion. Sign in to cancel the deletion request, or contact support.",
            code="ACCOUNT_PENDING_DELETION",
            details={
                "deletion_scheduled_for": account.deletion_scheduled_for.isoformat()
                if account.deletion_scheduled_for
                else None
            },
        )
    if account.tokens_valid_after is not None and claims.auth_time < account.tokens_valid_after:
        raise UnauthorizedError(
            "Your session is no longer valid. Please sign in again.", code="TOKEN_REVOKED"
        )
    return account


def get_current_account(claims: CurrentClaims, db: DbSession) -> Account:
    """Authenticated account; pending-deletion accounts are still allowed here."""
    return _load_account(db, claims, allow_pending_deletion=True)


def get_active_account(claims: CurrentClaims, db: DbSession) -> Account:
    """Authenticated account that is not pending deletion (normal app access)."""
    return _load_account(db, claims, allow_pending_deletion=False)


CurrentAccount = Annotated[Account, Depends(get_current_account)]
ActiveAccount = Annotated[Account, Depends(get_active_account)]


def require_roles(*roles: AccountRole) -> Callable[..., Account]:
    allowed = set(roles)

    def dependency(account: ActiveAccount) -> Account:
        if account.role not in allowed:
            raise ForbiddenError("Your account role cannot access this resource.", code="ROLE_FORBIDDEN")
        return account

    return dependency


RequireAdmin = Annotated[Account, Depends(require_roles(AccountRole.ADMIN))]
RequireCitizen = Annotated[Account, Depends(require_roles(AccountRole.CITIZEN))]
RequireVolunteer = Annotated[Account, Depends(require_roles(AccountRole.VOLUNTEER))]
RequireReviewer = Annotated[
    Account, Depends(require_roles(AccountRole.INSTITUTION_REVIEWER, AccountRole.ADMIN))
]


# ── Pagination ──────────────────────────────────────────────────
@dataclass(frozen=True)
class Pagination:
    page: int
    page_size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def pagination(
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Pagination:
    return Pagination(page=page, page_size=page_size)


PaginationDep = Annotated[Pagination, Depends(pagination)]


# ── Rate limiting ───────────────────────────────────────────────
def rate_limit(limit: int, window_seconds: int, scope: str) -> Callable[..., None]:
    """Per-identity fixed-window limiter (token subject when present, else client IP)."""

    def dependency(request: Request, claims: OptionalClaims) -> None:
        ident = claims.uid if claims is not None else (client_ip_ctx.get() or "unknown")
        check_rate_limit(f"{scope}:{ident}", limit=limit, window_seconds=window_seconds)

    return dependency
