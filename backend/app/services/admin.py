"""Admin operations: metrics, moderation, taxonomy/settings management, institutions, jobs."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnprocessableError,
)
from app.core.time import utcnow
from app.models.account import Account, Institution
from app.models.enums import (
    ACTIVE_ASSIGNMENT_STATUSES,
    SOS_ACTIVE_STATUSES,
    AccountRole,
    AccountStatus,
    AssignmentStatus,
    DisputeStatus,
    OfferStatus,
    PointTxnType,
    PriorityTier,
    QualificationStatus,
    ReportStatus,
    RequestStatus,
    RiskLevel,
    VerificationStatus,
)
from app.models.requests import Assignment, HelpRequest, RequestOffer
from app.models.rewards import PointTransaction
from app.models.safety import AdminAction, AuditLog, Dispute, SafetyReport
from app.models.sos import SosEvent
from app.models.taxonomy import HelpCategory
from app.models.verification import IdentityVerification
from app.models.volunteer import Skill, VolunteerProfile, VolunteerQualification
from app.schemas.admin import (
    DashboardMetrics,
    MatchingCandidateRead,
    MatchingPreviewRead,
)
from app.schemas.verification import (
    InstitutionCreateRequest,
    InstitutionUpdateRequest,
)
from app.services.audit import record_admin_action
from app.services.notifications import create_notification
from app.services.points import display_name_for
from app.services.settings import DEFAULT_SETTINGS, get_setting, set_setting
from app.seed_data import QUALIFICATION_TYPES


def _require_admin(admin: Account) -> None:
    if admin.role != AccountRole.ADMIN:
        raise ForbiddenError("Admin access only.", code="ROLE_FORBIDDEN")


# ── Metrics ─────────────────────────────────────────────────────
def get_dashboard(db: Session) -> DashboardMetrics:
    now = utcnow()
    total_citizens = int(
        db.scalar(
            select(func.count(Account.id)).where(
                Account.role == AccountRole.CITIZEN, Account.status != AccountStatus.DELETED
            )
        )
        or 0
    )
    total_volunteers = int(
        db.scalar(
            select(func.count(Account.id)).where(
                Account.role == AccountRole.VOLUNTEER, Account.status != AccountStatus.DELETED
            )
        )
        or 0
    )
    approved_volunteers = int(
        db.scalar(
            select(func.count(IdentityVerification.id)).where(
                IdentityVerification.role == AccountRole.VOLUNTEER,
                IdentityVerification.status == VerificationStatus.APPROVED,
                (IdentityVerification.expires_at.is_(None)) | (IdentityVerification.expires_at > now),
            )
        )
        or 0
    )
    pending_verifications = int(
        db.scalar(
            select(func.count(IdentityVerification.id)).where(
                IdentityVerification.status == VerificationStatus.PENDING
            )
        )
        or 0
    )
    open_requests = int(
        db.scalar(
            select(func.count(HelpRequest.id)).where(
                HelpRequest.status.in_([RequestStatus.OPEN, RequestStatus.OFFERS_RECEIVED])
            )
        )
        or 0
    )
    active_assignments = int(
        db.scalar(
            select(func.count(Assignment.id)).where(Assignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES))
        )
        or 0
    )
    completed_tasks = int(
        db.scalar(select(func.count(Assignment.id)).where(Assignment.status == AssignmentStatus.COMPLETED)) or 0
    )
    sos_total = int(db.scalar(select(func.count(SosEvent.id))) or 0)
    sos_active = int(
        db.scalar(select(func.count(SosEvent.id)).where(SosEvent.status.in_(SOS_ACTIVE_STATUSES))) or 0
    )
    open_reports = int(
        db.scalar(
            select(func.count(SafetyReport.id)).where(
                SafetyReport.status.in_([ReportStatus.OPEN, ReportStatus.UNDER_REVIEW])
            )
        )
        or 0
    )
    open_disputes = int(
        db.scalar(
            select(func.count(Dispute.id)).where(Dispute.status.in_([DisputeStatus.OPEN, DisputeStatus.UNDER_REVIEW]))
        )
        or 0
    )
    pending_qualifications = int(
        db.scalar(
            select(func.count(VolunteerQualification.id)).where(
                VolunteerQualification.status == QualificationStatus.PENDING
            )
        )
        or 0
    )
    points_awarded = int(
        db.scalar(
            select(func.coalesce(func.sum(PointTransaction.points), 0)).where(PointTransaction.points > 0)
        )
        or 0
    )
    return DashboardMetrics(
        total_citizens=total_citizens,
        total_volunteers=total_volunteers,
        approved_volunteers=approved_volunteers,
        pending_verifications=pending_verifications,
        open_requests=open_requests,
        active_assignments=active_assignments,
        completed_tasks=completed_tasks,
        sos_events_total=sos_total,
        sos_events_active=sos_active,
        safety_reports_open=open_reports,
        disputes_open=open_disputes,
        pending_qualifications=pending_qualifications,
        points_awarded_total=points_awarded,
        generated_at=now,
    )


# ── Accounts ────────────────────────────────────────────────────
def list_accounts(
    db: Session,
    *,
    role: AccountRole | None = None,
    status: AccountStatus | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Account], int]:
    conditions = []
    if role is not None:
        conditions.append(Account.role == role)
    if status is not None:
        conditions.append(Account.status == status)
    if search:
        needle = f"%{search.strip()[:80]}%"
        conditions.append(Account.full_name.ilike(needle) | Account.phone.ilike(needle) | Account.email.ilike(needle))
    base = select(Account).where(*conditions)
    total = int(db.scalar(select(func.count()).select_from(base.subquery())) or 0)
    items = db.scalars(
        base.order_by(Account.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return list(items), total


def get_account(db: Session, account_id: uuid.UUID) -> Account:
    account = db.get(Account, account_id)
    if account is None:
        raise NotFoundError("Account not found.", code="ACCOUNT_NOT_FOUND")
    return account


def suspend_account(
    db: Session,
    admin: Account,
    account_id: uuid.UUID,
    reason: str,
    suspend_for_hours: int | None = None,
) -> Account:
    _require_admin(admin)
    account = db.scalar(select(Account).where(Account.id == account_id).with_for_update())
    if account is None:
        raise NotFoundError("Account not found.", code="ACCOUNT_NOT_FOUND")
    if account.role in (AccountRole.ADMIN, AccountRole.INSTITUTION_REVIEWER):
        raise ForbiddenError("Staff accounts cannot be suspended here.", code="ROLE_FORBIDDEN")
    if account.status == AccountStatus.SUSPENDED:
        raise ConflictError("Account is already suspended.", code="ALREADY_SUSPENDED")
    if account.status == AccountStatus.DELETED:
        raise ConflictError("Account was deleted.", code="ACCOUNT_DELETED")
    clean_reason = reason.strip()[:500]
    now = utcnow()
    account.status = AccountStatus.SUSPENDED
    account.suspended_reason = clean_reason
    account.suspended_at = now
    account.suspended_until = now + timedelta(hours=suspend_for_hours) if suspend_for_hours else None
    # Invalidate all existing tokens/refresh sessions so the account is cut off immediately.
    account.tokens_valid_after = now
    from app.services.auth import revoke_account_refresh_tokens

    revoke_account_refresh_tokens(db, account.id, now=now, reason="suspended")
    profile = db.get(VolunteerProfile, account.id)
    if profile is not None:
        profile.is_available = False
        profile.sos_opt_in = False
    pending_offers = db.scalars(
        select(RequestOffer).where(
            RequestOffer.volunteer_id == account.id, RequestOffer.status == OfferStatus.PENDING
        )
    ).all()
    for offer in pending_offers:
        offer.status = OfferStatus.WITHDRAWN
        offer.responded_at = now
    db.flush()
    # Requests whose only pending offers belonged to this volunteer go back to "open".
    affected_request_ids = {offer.request_id for offer in pending_offers}
    for request_id in affected_request_ids:
        request = db.get(HelpRequest, request_id)
        if request is None or request.status != RequestStatus.OFFERS_RECEIVED:
            continue
        remaining = db.scalar(
            select(func.count(RequestOffer.id)).where(
                RequestOffer.request_id == request.id,
                RequestOffer.status == OfferStatus.PENDING,
            )
        )
        if not remaining:
            request.status = RequestStatus.OPEN
    db.flush()
    create_notification(
        db,
        account.id,
        "account.suspended",
        "Account suspended",
        f"Your HelpX account has been suspended. Reason: {clean_reason}",
        data={"reason": clean_reason, "suspended_until": account.suspended_until.isoformat() if account.suspended_until else None},
    )
    record_admin_action(
        db,
        admin,
        "account.suspend",
        "account",
        account.id,
        reason=clean_reason,
        details={"suspend_for_hours": suspend_for_hours},
    )
    return account


def restore_account(db: Session, admin: Account, account_id: uuid.UUID, reason: str) -> Account:
    _require_admin(admin)
    account = db.scalar(select(Account).where(Account.id == account_id).with_for_update())
    if account is None:
        raise NotFoundError("Account not found.", code="ACCOUNT_NOT_FOUND")
    if account.status != AccountStatus.SUSPENDED:
        raise ConflictError("Account is not suspended.", code="NOT_SUSPENDED")
    clean_reason = reason.strip()[:500]
    account.status = AccountStatus.ACTIVE
    account.suspended_reason = None
    account.suspended_at = None
    account.suspended_until = None
    db.flush()
    create_notification(
        db,
        account.id,
        "account.restored",
        "Account restored",
        "Your HelpX account has been restored. Please sign in again.",
    )
    record_admin_action(
        db, admin, "account.restore", "account", account.id, reason=clean_reason, details={}
    )
    return account


def restore_expired_suspensions(db: Session, now: datetime | None = None) -> int:
    """Worker job: automatically restore time-limited suspensions."""
    now = now or utcnow()
    due = db.scalars(
        select(Account).where(
            Account.status == AccountStatus.SUSPENDED,
            Account.suspended_until.is_not(None),
            Account.suspended_until <= now,
        )
    ).all()
    for account in due:
        account.status = AccountStatus.ACTIVE
        account.suspended_reason = None
        account.suspended_at = None
        account.suspended_until = None
        create_notification(
            db,
            account.id,
            "account.restored",
            "Account restored",
            "Your temporary suspension has ended. Please sign in again.",
        )
        from app.services.audit import record_audit

        record_audit(
            db, "account.auto_restored", actor_role="system", entity_type="account", entity_id=account.id
        )
    if due:
        db.flush()
    return len(due)


# ── Requests monitoring / matching preview ──────────────────────
def list_all_requests(
    db: Session,
    *,
    status: RequestStatus | None = None,
    priority_tier: PriorityTier | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[HelpRequest], int]:
    conditions = []
    if status is not None:
        conditions.append(HelpRequest.status == status)
    if priority_tier is not None:
        conditions.append(HelpRequest.priority_tier == priority_tier)
    base = select(HelpRequest).where(*conditions)
    total = int(db.scalar(select(func.count()).select_from(base.subquery())) or 0)
    items = db.scalars(
        base.order_by(HelpRequest.created_at.desc(), HelpRequest.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).unique().all()
    return list(items), total


def preview_matching(
    db: Session, request_id: uuid.UUID, radius_km: float | None = None
) -> MatchingPreviewRead:
    from app.services.matching import find_ranked_volunteers

    request = db.get(HelpRequest, request_id)
    if request is None:
        raise NotFoundError("Request not found.", code="REQUEST_NOT_FOUND")
    if request.location is None or request.category is None:
        raise UnprocessableError(
            "Request needs a category and location before matching can run.", code="REQUEST_INCOMPLETE"
        )
    max_radius = float(get_setting(db, "max_matching_radius_km"))
    if radius_km is not None and (radius_km <= 0 or radius_km > max_radius):
        raise UnprocessableError(
            f"radius_km must be > 0 and <= {max_radius}.", code="INVALID_RADIUS"
        )
    effective_radius = float(radius_km or get_setting(db, "matching_radius_km"))
    effective_radius = min(effective_radius, max_radius)
    ranked = find_ranked_volunteers(db, request, radius_km=effective_radius, limit=50)
    candidates = [
        MatchingCandidateRead(
            volunteer_id=item.account_id,
            display_name=display_name_for(item.account.full_name),
            volunteer_code=item.profile.volunteer_code,
            distance_km=item.distance_km,
            score=item.score,
            breakdown=item.breakdown,
            active_tasks=item.active_tasks,
            completed_tasks=item.profile.completed_tasks_count,
            avg_rating=item.avg_rating,
            rating_count=item.rating_count,
        )
        for item in ranked
    ]
    return MatchingPreviewRead(
        request_id=request.id,
        category_slug=request.category.slug,
        subcategory=request.subcategory,
        radius_km=effective_radius,
        candidates=candidates,
        total_candidates=len(candidates),
    )


# ── Taxonomy ────────────────────────────────────────────────────
def list_categories_admin(db: Session) -> list[HelpCategory]:
    return list(db.scalars(select(HelpCategory).order_by(HelpCategory.sort_order.asc())).all())


def update_category(db: Session, admin: Account, category_id: uuid.UUID, payload) -> HelpCategory:
    _require_admin(admin)
    category = db.scalar(select(HelpCategory).where(HelpCategory.id == category_id).with_for_update())
    if category is None:
        raise NotFoundError("Category not found.", code="CATEGORY_NOT_FOUND")
    fields = payload.model_fields_set

    if "subcategories" in fields and payload.subcategories is not None:
        if not payload.subcategories:
            raise UnprocessableError("A category must keep at least one subcategory.", code="INVALID_SUBCATEGORIES")
        category.subcategories = payload.subcategories[:20]
    if "required_skills" in fields and payload.required_skills is not None:
        wanted = payload.required_skills
        known = set(db.scalars(select(Skill.code).where(Skill.code.in_(wanted))).all()) if wanted else set()
        unknown = [code for code in wanted if code not in known]
        if unknown:
            raise UnprocessableError(
                "Unknown skill code(s).", code="INVALID_SKILL", details={"unknown": unknown}
            )
        category.required_skills = wanted
    if "requires_qualifications" in fields and payload.requires_qualifications is not None:
        unknown = [q for q in payload.requires_qualifications if q not in QUALIFICATION_TYPES]
        if unknown:
            raise UnprocessableError(
                "Unknown qualification type(s).", code="INVALID_QUALIFICATION", details={"unknown": unknown}
            )
        category.requires_qualifications = payload.requires_qualifications
    if "priority_tier" in fields and payload.priority_tier is not None:
        if category.is_emergency and payload.priority_tier != PriorityTier.HIGH:
            raise BadRequestError(
                "Emergency categories must always remain high priority.", code="INVALID_PRIORITY"
            )
        category.priority_tier = payload.priority_tier
    if "risk_level" in fields and payload.risk_level is not None:
        category.risk_level = payload.risk_level
    if "min_volunteer_age" in fields and payload.min_volunteer_age is not None:
        category.min_volunteer_age = payload.min_volunteer_age
    if "allow_minor" in fields and payload.allow_minor is not None:
        if payload.allow_minor:
            if category.is_emergency or category.priority_tier != PriorityTier.LOW or category.risk_level != RiskLevel.LOW:
                raise BadRequestError(
                    "Minors may only be allowed for low-priority, low-risk, non-emergency categories.",
                    code="MINOR_NOT_PERMITTED",
                )
        category.allow_minor = payload.allow_minor
    if (
        category.allow_minor
        and (
            category.is_emergency
            or category.priority_tier != PriorityTier.LOW
            or category.risk_level != RiskLevel.LOW
        )
    ):
        raise BadRequestError(
            "Minors may only be allowed for low-priority, low-risk, non-emergency categories.",
            code="MINOR_NOT_PERMITTED",
        )
    if "points_difficulty" in fields and payload.points_difficulty is not None:
        category.points_difficulty = payload.points_difficulty
    if "sort_order" in fields and payload.sort_order is not None:
        category.sort_order = payload.sort_order
    if "name" in fields and payload.name is not None:
        category.name = payload.name.strip()
    if "description" in fields and payload.description is not None:
        category.description = payload.description.strip()
    if "is_active" in fields and payload.is_active is not None:
        if payload.is_active is False:
            open_count = int(
                db.scalar(
                    select(func.count(HelpRequest.id)).where(
                        HelpRequest.category_id == category.id,
                        HelpRequest.status.in_(
                            [
                                RequestStatus.OPEN,
                                RequestStatus.OFFERS_RECEIVED,
                                RequestStatus.VOLUNTEER_CONFIRMED,
                                RequestStatus.IN_PROGRESS,
                                RequestStatus.AWAITING_COMPLETION_CONFIRMATION,
                            ]
                        ),
                    )
                )
                or 0
            )
            if open_count:
                raise ConflictError(
                    "Cannot deactivate a category with active requests.", code="CATEGORY_IN_USE"
                )
        category.is_active = payload.is_active
    db.flush()
    record_admin_action(
        db,
        admin,
        "category.update",
        "help_category",
        category.id,
        reason="Category updated",
        details={"fields": sorted(fields)},
    )
    return category


# ── Settings ────────────────────────────────────────────────────
def update_setting(db: Session, admin: Account, key: str, value) -> None:
    _require_admin(admin)
    old = get_setting(db, key) if key in DEFAULT_SETTINGS else None
    set_setting(db, key, value, updated_by_id=admin.id)
    record_admin_action(
        db,
        admin,
        "setting.update",
        "platform_setting",
        key,
        reason="Setting updated",
        details={"old": old, "new": get_setting(db, key)},
    )


# ── Audit ───────────────────────────────────────────────────────
def list_audit_logs(
    db: Session,
    *,
    action: str | None = None,
    actor_id: uuid.UUID | None = None,
    entity_type: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> tuple[list[AuditLog], int]:
    conditions = []
    if action:
        conditions.append(AuditLog.action.ilike(f"{action.strip()[:60]}%"))
    if actor_id is not None:
        conditions.append(AuditLog.actor_id == actor_id)
    if entity_type:
        conditions.append(AuditLog.entity_type == entity_type)
    base = select(AuditLog).where(*conditions)
    total = int(db.scalar(select(func.count()).select_from(base.subquery())) or 0)
    items = db.scalars(
        base.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return list(items), total


# ── Institutions ────────────────────────────────────────────────
def list_admin_actions(
    db: Session,
    *,
    action: str | None = None,
    entity_type: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> tuple[list[AdminAction], int]:
    conditions = []
    if action:
        conditions.append(AdminAction.action == action.strip()[:60])
    if entity_type:
        conditions.append(AdminAction.entity_type == entity_type.strip()[:40])
    base = select(AdminAction).where(*conditions)
    total = int(db.scalar(select(func.count()).select_from(base.subquery())) or 0)
    items = db.scalars(
        base.order_by(AdminAction.created_at.desc(), AdminAction.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return list(items), total


def list_institutions(db: Session, *, active_only: bool = False) -> list[Institution]:
    stmt = select(Institution)
    if active_only:
        stmt = stmt.where(Institution.is_active.is_(True))
    return list(db.scalars(stmt.order_by(Institution.name.asc())).all())


def create_institution(db: Session, admin: Account, payload: InstitutionCreateRequest) -> Institution:
    _require_admin(admin)
    name = " ".join(payload.name.strip().split())
    if db.scalar(select(Institution.id).where(Institution.name == name)) is not None:
        raise ConflictError("An institution with this name already exists.", code="INSTITUTION_EXISTS")
    institution = Institution(
        name=name,
        institution_type=payload.institution_type,
        city=payload.city.strip(),
        state=payload.state.strip(),
        contact_email=(payload.contact_email or "").strip().lower() or None,
    )
    db.add(institution)
    db.flush()
    record_admin_action(
        db, admin, "institution.create", "institution", institution.id, reason="Institution created"
    )
    return institution


def update_institution(
    db: Session, admin: Account, institution_id: uuid.UUID, payload: InstitutionUpdateRequest
) -> Institution:
    _require_admin(admin)
    institution = db.get(Institution, institution_id)
    if institution is None:
        raise NotFoundError("Institution not found.", code="INSTITUTION_NOT_FOUND")
    fields = payload.model_fields_set
    if "name" in fields and payload.name is not None:
        name = " ".join(payload.name.strip().split())
        duplicate = db.scalar(
            select(Institution.id).where(Institution.name == name, Institution.id != institution.id)
        )
        if duplicate is not None:
            raise ConflictError("An institution with this name already exists.", code="INSTITUTION_EXISTS")
        institution.name = name
    if "institution_type" in fields and payload.institution_type is not None:
        institution.institution_type = payload.institution_type
    if "city" in fields and payload.city is not None:
        institution.city = payload.city.strip()
    if "state" in fields and payload.state is not None:
        institution.state = payload.state.strip()
    if "contact_email" in fields:
        institution.contact_email = (payload.contact_email or "").strip().lower() or None
    if "is_active" in fields and payload.is_active is not None:
        institution.is_active = payload.is_active
    db.flush()
    record_admin_action(
        db, admin, "institution.update", "institution", institution.id, reason="Institution updated",
        details={"fields": sorted(fields)},
    )
    return institution
