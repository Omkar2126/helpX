"""Safety reports and dispute resolution."""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.core.time import utcnow
from app.models.account import Account
from app.models.enums import (
    ACTIVE_ASSIGNMENT_STATUSES,
    AccountRole,
    AccountStatus,
    AssignmentStatus,
    DisputeOutcome,
    DisputeStatus,
    OfferStatus,
    ReportStatus,
    RequestStatus,
)
from app.models.requests import Assignment, HelpRequest, RequestOffer
from app.models.safety import Dispute, SafetyReport
from app.schemas.safety import SafetyReportCreateRequest, SafetyReportResolveRequest
from app.services import admin as admin_service
from app.services.audit import record_admin_action, record_audit
from app.services.completion import finalize_assignment_completion
from app.services.events import add_request_event
from app.services.notifications import create_notification, notify_admins
from app.services.requests import (
    latest_assignment_for,
    lock_request_row,
    rebroadcast_request,
)
from app.services.settings import get_setting


# ── Safety reports ──────────────────────────────────────────────
def create_safety_report(
    db: Session, account: Account, payload: SafetyReportCreateRequest
) -> SafetyReport:
    if payload.reported_account_id is not None:
        if payload.reported_account_id == account.id:
            raise ConflictError("You cannot report yourself.", code="SELF_REPORT")
        reported = db.get(Account, payload.reported_account_id)
        if reported is None or reported.status == AccountStatus.DELETED:
            raise NotFoundError("Reported account not found.", code="ACCOUNT_NOT_FOUND")
    if payload.assignment_id is not None:
        assignment = db.get(Assignment, payload.assignment_id)
        if assignment is None:
            raise NotFoundError("Assignment not found.", code="ASSIGNMENT_NOT_FOUND")
        request = db.get(HelpRequest, assignment.request_id)
        is_participant = (
            assignment.volunteer_id == account.id
            or (request is not None and request.citizen_id == account.id)
        )
        if not is_participant and account.role != AccountRole.ADMIN:
            raise NotFoundError("Assignment not found.", code="ASSIGNMENT_NOT_FOUND")
    report = SafetyReport(
        reporter_id=account.id,
        reported_account_id=payload.reported_account_id,
        request_id=payload.request_id,
        assignment_id=payload.assignment_id,
        category=payload.category,
        description=payload.description.strip(),
        severity=payload.severity,
        status=ReportStatus.OPEN,
    )
    db.add(report)
    db.flush()
    record_audit(
        db,
        "safety_report.created",
        actor=account,
        entity_type="safety_report",
        entity_id=report.id,
        details={"category": payload.category.value, "severity": payload.severity.value},
    )
    notify_admins(
        db,
        "admin.safety_report",
        f"Safety report ({payload.severity.value})",
        f"{account.full_name} reported a {payload.category.value.replace('_', ' ')} concern.",
        data={
            "safety_report_id": str(report.id),
            "severity": payload.severity.value,
            "reported_account_id": str(payload.reported_account_id) if payload.reported_account_id else None,
        },
    )
    return report


def list_my_reports(db: Session, account: Account, *, limit: int = 50) -> list[SafetyReport]:
    return list(
        db.scalars(
            select(SafetyReport)
            .where(SafetyReport.reporter_id == account.id)
            .order_by(SafetyReport.created_at.desc())
            .limit(limit)
        ).all()
    )


def list_reports_admin(
    db: Session,
    *,
    status: ReportStatus | None = None,
    severity=None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[SafetyReport], int]:
    conditions = []
    if status is not None:
        conditions.append(SafetyReport.status == status)
    if severity is not None:
        conditions.append(SafetyReport.severity == severity)
    base = select(SafetyReport).where(*conditions)
    total = int(db.scalar(select(func.count()).select_from(base.subquery())) or 0)
    items = db.scalars(
        base.order_by(SafetyReport.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return list(items), total


def resolve_report(
    db: Session, admin: Account, report_id: uuid.UUID, payload: SafetyReportResolveRequest
) -> SafetyReport:
    if admin.role != AccountRole.ADMIN:
        raise ForbiddenError("Admin access only.", code="ROLE_FORBIDDEN")
    report = db.scalar(select(SafetyReport).where(SafetyReport.id == report_id).with_for_update())
    if report is None:
        raise NotFoundError("Safety report not found.", code="REPORT_NOT_FOUND")
    if report.status not in (ReportStatus.OPEN, ReportStatus.UNDER_REVIEW):
        raise ConflictError("This safety report was already resolved.", code="ALREADY_RESOLVED")
    now = utcnow()
    report.status = ReportStatus.RESOLVED if payload.status == "resolved" else ReportStatus.DISMISSED
    report.resolution_note = payload.resolution_note.strip()
    report.resolved_by_id = admin.id
    report.resolved_at = now
    suspended = None
    if payload.suspend_reported_account and report.reported_account_id:
        target = db.get(Account, report.reported_account_id)
        if target is not None and target.status == AccountStatus.ACTIVE:
            admin_service.suspend_account(
                db,
                admin,
                target.id,
                payload.suspend_reason or payload.resolution_note,
                suspend_for_hours=None,
            )
            suspended = target.id
    db.flush()
    create_notification(
        db,
        report.reporter_id,
        "safety.report_resolved",
        "Safety report reviewed",
        f"Your safety report was reviewed and marked as {report.status.value}. "
        f"Note: {report.resolution_note[:200]}",
        data={"safety_report_id": str(report.id)},
    )
    record_admin_action(
        db,
        admin,
        "safety_report.resolve",
        "safety_report",
        report.id,
        reason=report.resolution_note,
        details={"status": report.status.value, "suspended_account_id": str(suspended) if suspended else None},
    )
    return report


# ── Disputes ────────────────────────────────────────────────────
def _dispute_party_ids(db: Session, dispute: Dispute) -> tuple[uuid.UUID | None, uuid.UUID | None]:
    request = db.get(HelpRequest, dispute.request_id)
    assignment = db.get(Assignment, dispute.assignment_id) if dispute.assignment_id else None
    citizen_id = request.citizen_id if request is not None else None
    volunteer_id = assignment.volunteer_id if assignment is not None else None
    return citizen_id, volunteer_id


def _party_ids_for_request(db: Session, request_id: uuid.UUID) -> set[uuid.UUID]:
    ids: set[uuid.UUID] = set()
    request = db.get(HelpRequest, request_id)
    if request is not None:
        ids.add(request.citizen_id)
    assignment = latest_assignment_for(db, request_id)
    if assignment is not None:
        ids.add(assignment.volunteer_id)
    return ids


def list_disputes_admin(
    db: Session,
    *,
    status: DisputeStatus | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Dispute], int]:
    conditions = []
    if status is not None:
        conditions.append(Dispute.status == status)
    base = select(Dispute).where(*conditions)
    total = int(db.scalar(select(func.count()).select_from(base.subquery())) or 0)
    items = db.scalars(
        base.order_by(Dispute.created_at.desc(), Dispute.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).unique().all()
    return list(items), total


def get_dispute_for_account(db: Session, account: Account, dispute_id: uuid.UUID) -> Dispute:
    dispute = db.get(Dispute, dispute_id)
    if dispute is None:
        raise NotFoundError("Dispute not found.", code="DISPUTE_NOT_FOUND")
    if account.role == AccountRole.ADMIN:
        return dispute
    if account.id not in _party_ids_for_request(db, dispute.request_id):
        raise NotFoundError("Dispute not found.", code="DISPUTE_NOT_FOUND")
    return dispute


def list_my_disputes(db: Session, account: Account, *, limit: int = 50) -> list[Dispute]:
    request_ids = set(
        db.scalars(select(HelpRequest.id).where(HelpRequest.citizen_id == account.id)).all()
    )
    request_ids.update(
        db.scalars(select(Assignment.request_id).where(Assignment.volunteer_id == account.id)).all()
    )
    if not request_ids:
        return []
    return list(
        db.scalars(
            select(Dispute)
            .where((Dispute.request_id.in_(request_ids)) | (Dispute.raised_by_id == account.id))
            .order_by(Dispute.created_at.desc())
            .limit(limit)
        ).unique().all()
    )


def resolve_dispute(db: Session, admin: Account, dispute_id: uuid.UUID, payload) -> Dispute:
    if admin.role != AccountRole.ADMIN:
        raise ForbiddenError("Admin access only.", code="ROLE_FORBIDDEN")
    dispute = db.scalar(select(Dispute).where(Dispute.id == dispute_id).with_for_update())
    if dispute is None:
        raise NotFoundError("Dispute not found.", code="DISPUTE_NOT_FOUND")
    if dispute.status not in (DisputeStatus.OPEN, DisputeStatus.UNDER_REVIEW):
        raise ConflictError("This dispute was already resolved.", code="ALREADY_RESOLVED")

    request = lock_request_row(db, dispute.request_id)
    assignment = (
        db.scalar(select(Assignment).where(Assignment.id == dispute.assignment_id).with_for_update())
        if dispute.assignment_id
        else None
    )
    if assignment is None:
        assignment = latest_assignment_for(db, request.id)
    note = payload.resolution_note.strip()
    outcome = payload.outcome
    now = utcnow()
    citizen_id = request.citizen_id
    volunteer_id = assignment.volunteer_id if assignment is not None else None
    active_statuses = set(ACTIVE_ASSIGNMENT_STATUSES)

    if outcome == DisputeOutcome.COMPLETE_TASK:
        if assignment is None:
            raise ConflictError("There is no assignment to complete.", code="NO_ASSIGNMENT")
        if assignment.status not in active_statuses:
            raise ConflictError(
                "Only an active or disputed assignment can be completed by resolution.",
                code="INVALID_ASSIGNMENT_STATE",
            )
        finalize_assignment_completion(
            db, request, assignment, actor_id=admin.id, source="dispute_resolved_complete", now=now
        )
    elif outcome == DisputeOutcome.CANCEL_TASK:
        if assignment is not None and assignment.status in active_statuses:
            assignment.status = AssignmentStatus.CANCELED
            assignment.canceled_at = now
            assignment.canceled_by_id = admin.id
            assignment.cancel_reason = f"Canceled by support after dispute review: {note}"[:300]
        request.status = RequestStatus.CANCELED
        request.canceled_at = now
        request.canceled_by_id = admin.id
        request.cancel_reason = "Canceled by support after dispute review"
        pending_offers = db.scalars(
            select(RequestOffer).where(
                RequestOffer.request_id == request.id, RequestOffer.status == OfferStatus.PENDING
            )
        ).all()
        for offer in pending_offers:
            offer.status = OfferStatus.REJECTED
            offer.responded_at = now
        db.flush()
        add_request_event(
            db, request, "request.canceled", actor_id=admin.id, payload={"reason": "dispute_resolved_cancel"}
        )
    elif outcome == DisputeOutcome.REOPEN:
        canceled_volunteer: set[uuid.UUID] = set()
        if assignment is not None and assignment.status in active_statuses:
            assignment.status = AssignmentStatus.CANCELED
            assignment.canceled_at = now
            assignment.canceled_by_id = admin.id
            assignment.cancel_reason = "Canceled so the request can be reopened after dispute review"
            canceled_volunteer.add(assignment.volunteer_id)
        pending_offers = db.scalars(
            select(RequestOffer).where(
                RequestOffer.request_id == request.id, RequestOffer.status == OfferStatus.PENDING
            )
        ).all()
        for offer in pending_offers:
            offer.status = OfferStatus.REJECTED
            offer.responded_at = now
        expiry_hours = int(get_setting(db, "request_expiry_hours"))
        request.status = RequestStatus.OPEN
        request.completed_at = None
        request.canceled_at = None
        request.cancel_reason = None
        request.expires_at = now + timedelta(hours=expiry_hours)
        db.flush()
        add_request_event(
            db, request, "request.reopened", actor_id=admin.id, payload={"reason": "dispute_resolved_reopen"}
        )
        rebroadcast_request(db, request, exclude_volunteer_ids=canceled_volunteer)
    else:  # pragma: no cover - pydantic restricts values
        raise ConflictError("Unknown dispute outcome.", code="INVALID_OUTCOME")

    dispute.outcome = outcome
    dispute.status = DisputeStatus.RESOLVED
    dispute.resolution_note = note
    dispute.resolved_by_id = admin.id
    dispute.resolved_at = now
    db.flush()
    add_request_event(
        db,
        request,
        "dispute.resolved",
        actor_id=admin.id,
        payload={"dispute_id": str(dispute.id), "outcome": outcome.value},
    )
    outcome_label = {
        DisputeOutcome.COMPLETE_TASK: "completed in the volunteer's favour",
        DisputeOutcome.CANCEL_TASK: "canceled",
        DisputeOutcome.REOPEN: "reopened for a new volunteer",
    }[outcome]
    body = f"Support reviewed the dispute on \"{request.title[:80]}\". Outcome: the request was {outcome_label}. Note: {note[:200]}"
    for party_id in {pid for pid in (citizen_id, volunteer_id) if pid is not None}:
        create_notification(
            db,
            party_id,
            "dispute.resolved",
            "Dispute resolved",
            body,
            data={"dispute_id": str(dispute.id), "request_id": str(request.id), "outcome": outcome.value},
        )
    record_admin_action(
        db,
        admin,
        "dispute.resolve",
        "dispute",
        dispute.id,
        reason=note,
        details={"outcome": outcome.value, "request_id": str(request.id)},
    )
    return dispute
