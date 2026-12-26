"""Administration and institution-reviewer endpoints."""


import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import (
    DbSession,
    PaginationDep,
    RequireAdmin,
    RequireReviewer,
    rate_limit,
    require_roles,
)
from app.core.errors import NotFoundError
from app.core.time import age_years, utcnow
from app.models.account import Account, CitizenProfile
from app.models.enums import (
    AccountRole,
    AccountStatus,
    DisputeStatus,
    PriorityTier,
    ReportStatus,
    RequestStatus,
    Severity,
    SosStatus,
    VerificationStatus,
)
from app.models.requests import Assignment
from app.models.safety import AdminAction
from app.models.volunteer import VolunteerProfile
from app.schemas.admin import (
    AccountAdminRead,
    AdminActionRead,
    AuditLogRead,
    CategoryUpdateRequest,
    DashboardMetrics,
    MatchingPreviewRead,
    PointsAdjustRequest,
    PointsReverseRequest,
    RestoreAccountRequest,
    SettingRead,
    SettingUpdateRequest,
    SuspendAccountRequest,
)
from app.schemas.common import Page
from app.schemas.request import (
    DisputeRead,
    DisputeResolveRequest,
    RequestDetailRead,
    RequestRead,
    TaskRead,
)
from app.schemas.rewards import PointTransactionRead
from app.schemas.safety import SafetyReportRead, SafetyReportResolveRequest
from app.schemas.sos import (
    SosAdminEscalateRequest,
    SosAdminResolveRequest,
    SosRead,
)
from app.schemas.taxonomy import CategoryRead
from app.schemas.verification import (
    AdminVerificationRead,
    DownloadUrlResponse,
    InstitutionCreateRequest,
    InstitutionRead,
    InstitutionUpdateRequest,
    QualificationDecisionRequest,
    QualificationRead,
    VerificationDecisionRequest,
    VerificationRevokeRequest,
)
from app.services import admin as admin_service
from app.services import points as points_service
from app.services import requests as request_service
from app.services import safety as safety_service
from app.services import sos as sos_service
from app.services import verifications as verification_service
from app.services.assignments import task_read_model, volunteer_public
from app.services.audit import record_admin_action
from app.services.settings import describe_settings, get_all_settings, get_setting
from app.services.points import display_name_for

router = APIRouter(prefix="/admin", tags=["admin"])

ReviewerAccount = Annotated[
    Account, Depends(require_roles(AccountRole.ADMIN, AccountRole.INSTITUTION_REVIEWER))
]


# ── Serializers ─────────────────────────────────────────────────
def _admin_verification_read(db: DbSession, verification, applicant, institution_name):
    read = AdminVerificationRead.model_validate(verification)
    read.applicant_name = applicant.full_name
    read.applicant_phone = applicant.phone
    read.applicant_email = applicant.email
    read.institution_name = institution_name
    if applicant.role == AccountRole.VOLUNTEER:
        profile = db.get(VolunteerProfile, applicant.id)
        dob = profile.date_of_birth if profile is not None else None
    else:
        profile = db.get(CitizenProfile, applicant.id)
        dob = profile.date_of_birth if profile is not None else None
    if dob is not None:
        age = age_years(dob)
        read.applicant_age = age
        read.applicant_is_minor = age is not None and age < 18
    return read


# ── Dashboard ───────────────────────────────────────────────────
@router.get("/dashboard", response_model=DashboardMetrics)
def dashboard(admin: RequireAdmin, db: DbSession) -> DashboardMetrics:
    return admin_service.get_dashboard(db)


# ── Verification review (admin + institution reviewer) ──────────
@router.get("/verifications", response_model=Page[AdminVerificationRead])
def list_verifications(
    reviewer: ReviewerAccount,
    db: DbSession,
    pagination: PaginationDep,
    status_filter: Annotated[VerificationStatus | None, Query(alias="status")] = None,
) -> Page[AdminVerificationRead]:
    rows, total = verification_service.list_verifications(
        db, reviewer, status=status_filter, page=pagination.page, page_size=pagination.page_size
    )
    return Page(
        items=[_admin_verification_read(db, v, applicant, inst) for v, applicant, inst in rows],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )


@router.get("/verifications/{verification_id}", response_model=AdminVerificationRead)
def get_verification(verification_id: uuid.UUID, reviewer: ReviewerAccount, db: DbSession) -> AdminVerificationRead:
    verification, applicant, institution_name = verification_service.get_verification_for_review(
        db, reviewer, verification_id
    )
    return _admin_verification_read(db, verification, applicant, institution_name)


@router.post("/verifications/{verification_id}/decision", response_model=AdminVerificationRead)
def decide_verification(
    verification_id: uuid.UUID,
    payload: VerificationDecisionRequest,
    reviewer: ReviewerAccount,
    db: DbSession,
) -> AdminVerificationRead:
    verification_service.decide_verification(db, reviewer, verification_id, payload.decision, payload.reason)
    verification, applicant, institution_name = verification_service.get_verification_for_review(
        db, reviewer, verification_id
    )
    return _admin_verification_read(db, verification, applicant, institution_name)


@router.post("/verifications/{verification_id}/revoke", response_model=AdminVerificationRead)
def revoke_verification(
    verification_id: uuid.UUID, payload: VerificationRevokeRequest, admin: RequireAdmin, db: DbSession
) -> AdminVerificationRead:
    verification_service.revoke_verification(db, admin, verification_id, payload.reason)
    verification, applicant, institution_name = verification_service.get_verification_for_review(
        db, admin, verification_id
    )
    return _admin_verification_read(db, verification, applicant, institution_name)


@router.get(
    "/verifications/{verification_id}/documents/{document_id}/download-url",
    response_model=DownloadUrlResponse,
)
def verification_document_url(
    verification_id: uuid.UUID, document_id: uuid.UUID, reviewer: ReviewerAccount, db: DbSession
) -> DownloadUrlResponse:
    url, expires_in = verification_service.issue_document_download_url(db, reviewer, verification_id, document_id)
    return DownloadUrlResponse(url=url, expires_in=expires_in)


# ── Qualifications ──────────────────────────────────────────────
@router.get("/qualifications", response_model=list[QualificationRead])
def pending_qualifications(admin: RequireAdmin, db: DbSession) -> list[QualificationRead]:
    return [
        QualificationRead.model_validate(q) for q in verification_service.list_pending_qualifications(db, admin)
    ]


@router.post("/qualifications/{qualification_id}/review", response_model=QualificationRead)
def review_qualification(
    qualification_id: uuid.UUID, payload: QualificationDecisionRequest, admin: RequireAdmin, db: DbSession
) -> QualificationRead:
    qualification = verification_service.review_qualification(
        db, admin, qualification_id, payload.decision, payload.note
    )
    return QualificationRead.model_validate(qualification)


# ── Requests, matching, assignments ─────────────────────────────
@router.get("/requests", response_model=Page[RequestRead])
def list_requests(
    admin: RequireAdmin,
    db: DbSession,
    pagination: PaginationDep,
    status_filter: Annotated[RequestStatus | None, Query(alias="status")] = None,
    priority_tier: PriorityTier | None = None,
) -> Page[RequestRead]:
    from app.services.presenters import request_read

    items, total = admin_service.list_all_requests(
        db, status=status_filter, priority_tier=priority_tier, page=pagination.page, page_size=pagination.page_size
    )
    return Page(
        items=[request_read(db, item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )


@router.get("/requests/{request_id}", response_model=RequestDetailRead)
def admin_get_request(request_id: uuid.UUID, admin: RequireAdmin, db: DbSession) -> RequestDetailRead:
    from app.services.presenters import request_detail_read

    request = request_service.get_request_or_404(db, request_id)
    return request_detail_read(db, request)


@router.get("/requests/{request_id}/matching", response_model=MatchingPreviewRead)
def matching_preview(
    request_id: uuid.UUID,
    admin: RequireAdmin,
    db: DbSession,
    radius_km: Annotated[float | None, Query(gt=0, le=50)] = None,
) -> MatchingPreviewRead:
    return admin_service.preview_matching(db, request_id, radius_km=radius_km)


@router.get("/assignments/{assignment_id}", response_model=TaskRead)
def admin_get_assignment(assignment_id: uuid.UUID, admin: RequireAdmin, db: DbSession) -> TaskRead:
    assignment = db.get(Assignment, assignment_id)
    if assignment is None:
        raise NotFoundError("Task not found.", code="TASK_NOT_FOUND")
    read = task_read_model(db, assignment)
    read.volunteer = volunteer_public(db, assignment.volunteer_id)
    read.review = {
        "volunteer_id": str(assignment.volunteer_id),
        "request_status": assignment.request.status.value if assignment.request else None,
    }
    return read


@router.post("/assignments/{assignment_id}/reverse-points", response_model=PointTransactionRead)
def reverse_points(
    assignment_id: uuid.UUID, payload: PointsReverseRequest, admin: RequireAdmin, db: DbSession
) -> PointTransactionRead:
    txn = points_service.reverse_assignment_points(db, admin, assignment_id, payload.reason)
    record_admin_action(
        db, admin, "points.reverse", "assignment", assignment_id, reason=payload.reason,
        details={"points": txn.points},
    )
    return PointTransactionRead.model_validate(txn)


# ── Points adjustment ───────────────────────────────────────────
@router.post("/volunteers/{volunteer_id}/points/adjust", response_model=PointTransactionRead)
def adjust_points(
    volunteer_id: uuid.UUID, payload: PointsAdjustRequest, admin: RequireAdmin, db: DbSession
) -> PointTransactionRead:
    txn = points_service.adjust_points(db, admin, volunteer_id, payload.points, payload.reason)
    record_admin_action(
        db, admin, "points.adjust", "account", volunteer_id, reason=payload.reason,
        details={"points": payload.points, "transaction_id": str(txn.id)},
    )
    return PointTransactionRead.model_validate(txn)


# ── SOS ─────────────────────────────────────────────────────────
@router.get("/sos", response_model=Page[SosRead])
def admin_list_sos(
    admin: RequireAdmin,
    db: DbSession,
    pagination: PaginationDep,
    status_filter: Annotated[SosStatus | None, Query(alias="status")] = None,
) -> Page[SosRead]:
    items, total = sos_service.admin_list_sos(
        db, status=status_filter, page=pagination.page, page_size=pagination.page_size
    )
    return Page(
        items=[sos_service.sos_to_read(db, item, include_recipients=True) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )


@router.get("/sos/{sos_id}", response_model=SosRead)
def admin_get_sos(sos_id: uuid.UUID, admin: RequireAdmin, db: DbSession) -> SosRead:
    from app.models.sos import SosEvent

    sos = db.get(SosEvent, sos_id)
    if sos is None:
        raise NotFoundError("SOS event not found.", code="SOS_NOT_FOUND")
    return sos_service.sos_to_read(db, sos, include_recipients=True)


@router.post("/sos/{sos_id}/escalate", response_model=SosRead)
def admin_escalate_sos(
    sos_id: uuid.UUID, payload: SosAdminEscalateRequest, admin: RequireAdmin, db: DbSession
) -> SosRead:
    sos = sos_service.admin_escalate_sos(db, admin, sos_id, payload)
    return sos_service.sos_to_read(db, sos, include_recipients=True)


@router.post("/sos/{sos_id}/resolve", response_model=SosRead)
def admin_resolve_sos(
    sos_id: uuid.UUID, payload: SosAdminResolveRequest, admin: RequireAdmin, db: DbSession
) -> SosRead:
    sos = sos_service.admin_resolve_sos(db, admin, sos_id, payload)
    return sos_service.sos_to_read(db, sos, include_recipients=True)


# ── Safety reports & disputes ───────────────────────────────────
@router.get("/safety-reports", response_model=Page[SafetyReportRead])
def admin_list_reports(
    admin: RequireAdmin,
    db: DbSession,
    pagination: PaginationDep,
    status_filter: Annotated[ReportStatus | None, Query(alias="status")] = None,
    severity: Severity | None = None,
) -> Page[SafetyReportRead]:
    items, total = safety_service.list_reports_admin(
        db, status=status_filter, severity=severity, page=pagination.page, page_size=pagination.page_size
    )
    return Page(
        items=[SafetyReportRead.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )


@router.post("/safety-reports/{report_id}/resolve", response_model=SafetyReportRead)
def admin_resolve_report(
    report_id: uuid.UUID, payload: SafetyReportResolveRequest, admin: RequireAdmin, db: DbSession
) -> SafetyReportRead:
    report = safety_service.resolve_report(db, admin, report_id, payload)
    return SafetyReportRead.model_validate(report)


@router.get("/disputes", response_model=Page[DisputeRead])
def admin_list_disputes(
    admin: RequireAdmin,
    db: DbSession,
    pagination: PaginationDep,
    status_filter: Annotated[DisputeStatus | None, Query(alias="status")] = None,
) -> Page[DisputeRead]:
    items, total = safety_service.list_disputes_admin(
        db, status=status_filter, page=pagination.page, page_size=pagination.page_size
    )
    return Page(
        items=[DisputeRead.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )


@router.post("/disputes/{dispute_id}/resolve", response_model=DisputeRead)
def admin_resolve_dispute(
    dispute_id: uuid.UUID, payload: DisputeResolveRequest, admin: RequireAdmin, db: DbSession
) -> DisputeRead:
    dispute = safety_service.resolve_dispute(db, admin, dispute_id, payload)
    return DisputeRead.model_validate(dispute)


# ── Accounts ────────────────────────────────────────────────────
@router.get("/accounts", response_model=Page[AccountAdminRead])
def list_accounts(
    admin: RequireAdmin,
    db: DbSession,
    pagination: PaginationDep,
    role: AccountRole | None = None,
    status_filter: Annotated[AccountStatus | None, Query(alias="status")] = None,
    search: Annotated[str | None, Query(max_length=80)] = None,
) -> Page[AccountAdminRead]:
    items, total = admin_service.list_accounts(
        db, role=role, status=status_filter, search=search, page=pagination.page, page_size=pagination.page_size
    )
    return Page(
        items=[AccountAdminRead.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )


@router.get("/accounts/{account_id}", response_model=AccountAdminRead)
def get_account(account_id: uuid.UUID, admin: RequireAdmin, db: DbSession) -> AccountAdminRead:
    return AccountAdminRead.model_validate(admin_service.get_account(db, account_id))


@router.post("/accounts/{account_id}/suspend", response_model=AccountAdminRead)
def suspend_account(
    account_id: uuid.UUID, payload: SuspendAccountRequest, admin: RequireAdmin, db: DbSession
) -> AccountAdminRead:
    account = admin_service.suspend_account(
        db, admin, account_id, payload.reason, suspend_for_hours=payload.suspend_for_hours
    )
    return AccountAdminRead.model_validate(account)


@router.post("/accounts/{account_id}/restore", response_model=AccountAdminRead)
def restore_account(
    account_id: uuid.UUID, payload: RestoreAccountRequest, admin: RequireAdmin, db: DbSession
) -> AccountAdminRead:
    account = admin_service.restore_account(db, admin, account_id, payload.reason)
    return AccountAdminRead.model_validate(account)


# ── Taxonomy ────────────────────────────────────────────────────
@router.get("/categories", response_model=list[CategoryRead])
def admin_list_categories(admin: RequireAdmin, db: DbSession) -> list[CategoryRead]:
    return [CategoryRead.model_validate(c) for c in admin_service.list_categories_admin(db)]


@router.patch("/categories/{category_id}", response_model=CategoryRead)
def admin_update_category(
    category_id: uuid.UUID, payload: CategoryUpdateRequest, admin: RequireAdmin, db: DbSession
) -> CategoryRead:
    category = admin_service.update_category(db, admin, category_id, payload)
    return CategoryRead.model_validate(category)


# ── Institutions ────────────────────────────────────────────────
@router.get("/institutions", response_model=list[InstitutionRead])
def admin_list_institutions(admin: RequireAdmin, db: DbSession) -> list[InstitutionRead]:
    return [InstitutionRead.model_validate(i) for i in admin_service.list_institutions(db, active_only=False)]


@router.post("/institutions", response_model=InstitutionRead, status_code=status.HTTP_201_CREATED)
def admin_create_institution(
    payload: InstitutionCreateRequest, admin: RequireAdmin, db: DbSession
) -> InstitutionRead:
    return InstitutionRead.model_validate(admin_service.create_institution(db, admin, payload))


@router.patch("/institutions/{institution_id}", response_model=InstitutionRead)
def admin_update_institution(
    institution_id: uuid.UUID, payload: InstitutionUpdateRequest, admin: RequireAdmin, db: DbSession
) -> InstitutionRead:
    return InstitutionRead.model_validate(admin_service.update_institution(db, admin, institution_id, payload))


# ── Settings ────────────────────────────────────────────────────
@router.get("/settings", response_model=list[SettingRead])
def admin_get_settings(admin: RequireAdmin, db: DbSession) -> list[SettingRead]:
    values = get_all_settings(db)
    overridden = set(values.get("_overridden") or [])
    result = []
    for meta in describe_settings():
        key = meta["key"]
        result.append(
            SettingRead(
                key=key,
                value=values[key],
                default=meta["default"],
                type=meta["type"],
                description=meta["description"],
                is_override=key in overridden,
            )
        )
    return result


@router.patch("/settings/{key}", response_model=SettingRead)
def admin_update_setting(
    key: str, payload: SettingUpdateRequest, admin: RequireAdmin, db: DbSession
) -> SettingRead:
    admin_service.update_setting(db, admin, key, payload.value)
    db.flush()
    meta = next((m for m in describe_settings() if m["key"] == key), None)
    if meta is None:
        raise NotFoundError("Setting not found.", code="SETTING_NOT_FOUND")
    return SettingRead(
        key=key,
        value=get_setting(db, key),
        default=meta["default"],
        type=meta["type"],
        description=meta["description"],
        is_override=True,
    )


# ── Audit logs & admin actions ──────────────────────────────────
@router.get("/audit-logs", response_model=Page[AuditLogRead])
def admin_audit_logs(
    admin: RequireAdmin,
    db: DbSession,
    pagination: PaginationDep,
    action: Annotated[str | None, Query(max_length=60)] = None,
    actor_id: uuid.UUID | None = None,
    entity_type: Annotated[str | None, Query(max_length=40)] = None,
) -> Page[AuditLogRead]:
    items, total = admin_service.list_audit_logs(
        db,
        action=action,
        actor_id=actor_id,
        entity_type=entity_type,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return Page(
        items=[AuditLogRead.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )


@router.get("/actions", response_model=Page[AdminActionRead])
def admin_actions(
    admin: RequireAdmin,
    db: DbSession,
    pagination: PaginationDep,
    action: Annotated[str | None, Query(max_length=60)] = None,
    entity_type: Annotated[str | None, Query(max_length=40)] = None,
) -> Page[AdminActionRead]:
    items, total = admin_service.list_admin_actions(
        db,
        action=action,
        entity_type=entity_type,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return Page(
        items=[AdminActionRead.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )


# ── Verification helper: display name (kept for future admin listings) ──
def _display_name(full_name: str) -> str:
    return display_name_for(full_name)
