"""Identity verification workflow: applications, private uploads, review, qualifications."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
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
    AccountRole,
    AccountStatus,
    QualificationStatus,
    ScanStatus,
    VerificationStatus,
    VolunteerType,
)
from app.models.verification import IdentityVerification, VerificationDocument
from app.models.volunteer import VolunteerProfile, VolunteerQualification
from app.schemas.verification import (
    DocumentUploadRequest,
    QualificationCreateRequest,
    VerificationCreateRequest,
)
from app.seed_data import QUALIFICATION_TYPES
from app.services.accounts import is_minor_profile, volunteer_age
from app.services.audit import record_admin_action, record_audit
from app.services.notifications import create_notification, notify_admins
from app.services.storage import (
    DOCUMENT_CONTENT_TYPES,
    build_storage_key,
    get_storage,
    sanitise_filename,
    scan_stored_object,
)
from app.services.verification_helpers import generate_volunteer_code

import logging

logger = logging.getLogger(__name__)

MAX_DOCUMENTS_PER_VERIFICATION = 5
_EDITABLE_STATUSES = (VerificationStatus.DRAFT, VerificationStatus.RESUBMISSION_REQUESTED)


def document_is_acceptable(document: VerificationDocument) -> bool:
    if document.uploaded_at is None:
        return False
    if document.scan_status == ScanStatus.CLEAN:
        return True
    settings = get_settings()
    # Unscanned is only acceptable when the ClamAV integration is intentionally
    # disabled in development/test (production config forbids scanner=none).
    return (
        document.scan_status == ScanStatus.UNSCANNED
        and settings.MALWARE_SCANNER == "none"
        and not settings.is_production
    )


# ── Applicant-side ──────────────────────────────────────────────
def get_my_verification(db: Session, account: Account) -> IdentityVerification | None:
    return db.scalar(
        select(IdentityVerification)
        .where(IdentityVerification.account_id == account.id)
        .order_by(IdentityVerification.created_at.desc())
    )


def _load_owned(db: Session, account: Account, verification_id: uuid.UUID) -> IdentityVerification:
    verification = db.get(IdentityVerification, verification_id)
    if verification is None or verification.account_id != account.id:
        raise NotFoundError("Verification application not found.", code="VERIFICATION_NOT_FOUND")
    return verification


def create_or_update_verification(
    db: Session, account: Account, payload: VerificationCreateRequest
) -> IdentityVerification:
    if account.role not in (AccountRole.CITIZEN, AccountRole.VOLUNTEER):
        raise ForbiddenError("Only citizen and volunteer accounts can submit verification.", code="ROLE_FORBIDDEN")
    if account.status != AccountStatus.ACTIVE:
        raise ForbiddenError("Account is not active.", code="ACCOUNT_NOT_ACTIVE")

    # Serialize verification creation per account.
    db.execute(select(Account.id).where(Account.id == account.id).with_for_update())
    now = utcnow()

    existing = get_my_verification(db, account)
    if existing is not None and existing.status == VerificationStatus.APPROVED:
        if existing.expires_at is None or existing.expires_at > now:
            raise ConflictError("Your identity verification is already approved.", code="ALREADY_VERIFIED")
        # Expired approval: start a renewal application.
        existing = None

    if existing is not None and existing.status == VerificationStatus.PENDING:
        raise ConflictError("Your verification is already under review.", code="VERIFICATION_ALREADY_SUBMITTED")
    if existing is not None and existing.status in _EDITABLE_STATUSES:
        if payload.document_type:
            existing.document_type = payload.document_type
        if account.role == AccountRole.VOLUNTEER:
            profile = db.get(VolunteerProfile, account.id)
            if profile is not None:
                if payload.guardian_consent is not None:
                    profile.guardian_consent = payload.guardian_consent
                    existing.guardian_consent = payload.guardian_consent
                if payload.guardian_contact is not None:
                    profile.guardian_contact = payload.guardian_contact
                    existing.guardian_contact = payload.guardian_contact
        db.flush()
        return existing

    verification = IdentityVerification(
        account_id=account.id,
        role=account.role,
        document_type=payload.document_type,
        status=VerificationStatus.DRAFT,
    )
    if account.role == AccountRole.VOLUNTEER:
        profile = db.get(VolunteerProfile, account.id)
        if profile is None:
            raise ConflictError("Volunteer profile is missing.", code="PROFILE_MISSING")
        if payload.guardian_consent is not None:
            profile.guardian_consent = payload.guardian_consent
        if payload.guardian_contact is not None:
            profile.guardian_contact = payload.guardian_contact
        verification.volunteer_type = profile.volunteer_type
        verification.institution_id = profile.institution_id
        verification.guardian_consent = profile.guardian_consent
        verification.guardian_contact = profile.guardian_contact
        if verification.volunteer_type == VolunteerType.STUDENT and verification.institution_id is None:
            raise UnprocessableError(
                "Student volunteers must have an institution on their profile.", code="INSTITUTION_REQUIRED"
            )
    db.add(verification)
    db.flush()
    record_audit(
        db, "verification.created", actor=account, entity_type="identity_verification", entity_id=verification.id
    )
    return verification


def create_document_upload(
    db: Session, account: Account, verification_id: uuid.UUID, payload: DocumentUploadRequest
) -> tuple[VerificationDocument, Any]:
    verification = _load_owned(db, account, verification_id)
    if verification.status not in _EDITABLE_STATUSES:
        raise ConflictError(
            "Documents can only be uploaded while the application is a draft or awaiting resubmission.",
            code="VERIFICATION_NOT_EDITABLE",
        )
    if payload.content_type not in DOCUMENT_CONTENT_TYPES:
        raise UnprocessableError(
            "Unsupported document type. Allowed: JPEG, PNG, PDF.", code="UNSUPPORTED_FILE_TYPE"
        )
    settings = get_settings()
    if payload.size_bytes > settings.MAX_DOCUMENT_SIZE_BYTES:
        raise UnprocessableError(
            f"Document exceeds the {settings.MAX_DOCUMENT_SIZE_BYTES // (1024 * 1024)} MB limit.",
            code="FILE_TOO_LARGE",
        )
    existing_docs = len(verification.documents)
    if existing_docs >= MAX_DOCUMENTS_PER_VERIFICATION:
        raise ConflictError("Maximum number of documents for this application has been reached.", code="TOO_MANY_DOCUMENTS")

    extension = {"image/jpeg": ".jpg", "image/png": ".png", "application/pdf": ".pdf"}.get(
        payload.content_type, ""
    )
    document_id = uuid.uuid4()
    storage_key = build_storage_key(
        "verifications", account.id, str(verification.id), f"{document_id}{extension}"
    )
    storage = get_storage()
    ticket = storage.create_upload_url(storage_key, payload.content_type, settings.UPLOAD_URL_TTL_SECONDS)

    document = VerificationDocument(
        id=document_id,
        verification_id=verification.id,
        document_type=payload.document_type[:40],
        storage_key=storage_key,
        original_filename=sanitise_filename(payload.filename),
        content_type=payload.content_type,
        size_bytes=payload.size_bytes,
        scan_status=ScanStatus.PENDING,
    )
    db.add(document)
    db.flush()
    record_audit(
        db,
        "verification.document_upload_url_issued",
        actor=account,
        entity_type="verification_document",
        entity_id=document.id,
        details={"verification_id": str(verification.id)},
    )
    return document, ticket


def complete_document_upload(db: Session, account: Account, document_id: uuid.UUID) -> VerificationDocument:
    document = db.get(VerificationDocument, document_id)
    if document is None:
        raise NotFoundError("Document not found.", code="DOCUMENT_NOT_FOUND")
    verification = _load_owned(db, account, document.verification_id)
    if verification.status not in _EDITABLE_STATUSES:
        raise ConflictError("This document can no longer be modified.", code="VERIFICATION_NOT_EDITABLE")

    settings = get_settings()
    storage = get_storage()
    meta = storage.head(document.storage_key)
    if meta is None:
        raise ConflictError(
            "The file has not been uploaded to the signed URL yet.", code="UPLOAD_NOT_FOUND"
        )
    if meta.size_bytes <= 0:
        raise UnprocessableError("Uploaded file is empty.", code="EMPTY_FILE")
    if meta.size_bytes > settings.MAX_DOCUMENT_SIZE_BYTES:
        # Remove oversized upload so it cannot linger in private storage.
        try:
            storage.delete(document.storage_key)
        except Exception:  # pragma: no cover
            logger.warning("could not delete oversized upload %s", document.storage_key)
        raise UnprocessableError("Uploaded file exceeds the size limit.", code="FILE_TOO_LARGE")

    document.size_bytes = meta.size_bytes
    scan = scan_stored_object(storage, document.storage_key, settings.MAX_DOCUMENT_SIZE_BYTES)
    document.scan_status = scan.status
    document.scan_details = (scan.details or "")[:255] or None
    document.uploaded_at = utcnow()
    db.flush()

    record_audit(
        db,
        "verification.document_uploaded",
        actor=account,
        entity_type="verification_document",
        entity_id=document.id,
        details={"scan_status": scan.status.value, "size_bytes": meta.size_bytes},
    )
    if scan.status == ScanStatus.INFECTED:
        logger.error("Malware detected in verification document %s", document.id)
        create_notification(
            db,
            account.id,
            "verification.document_rejected",
            "Document rejected by security scan",
            "One of your uploaded documents failed our security scan. Please upload a clean copy.",
            data={"verification_id": str(verification.id), "document_id": str(document.id)},
        )
    return document


def submit_verification(db: Session, account: Account, verification_id: uuid.UUID) -> IdentityVerification:
    verification = _load_owned(db, account, verification_id)
    if verification.status not in _EDITABLE_STATUSES:
        raise ConflictError(
            "Only draft or resubmission-requested applications can be submitted.", code="INVALID_STATUS"
        )

    completed_docs = [d for d in verification.documents if d.uploaded_at is not None]
    if not completed_docs:
        raise UnprocessableError(
            "Upload at least one identity document before submitting.", code="DOCUMENTS_REQUIRED"
        )
    not_ready = [
        d for d in completed_docs
        if d.scan_status in (ScanStatus.PENDING, ScanStatus.FAILED) or d.scan_status == ScanStatus.INFECTED
    ]
    if not_ready:
        raise UnprocessableError(
            "Some uploaded documents failed or are awaiting a security scan. Remove or replace them.",
            code="DOCUMENT_NOT_READY",
            details={"document_ids": [str(d.id) for d in not_ready]},
        )
    if not any(document_is_acceptable(d) for d in completed_docs):
        raise UnprocessableError("No acceptable documents were uploaded.", code="DOCUMENTS_REQUIRED")

    if account.role == AccountRole.VOLUNTEER:
        profile = db.get(VolunteerProfile, account.id)
        if profile is None:
            raise ConflictError("Volunteer profile is missing.", code="PROFILE_MISSING")
        age = volunteer_age(profile)
        if age is None:
            raise UnprocessableError("Date of birth is required for volunteer verification.", code="DOB_REQUIRED")
        if profile.volunteer_type == VolunteerType.ADULT and age < 18:
            raise UnprocessableError("Adult volunteers must be 18 or older.", code="AGE_NOT_ELIGIBLE")
        if profile.volunteer_type == VolunteerType.STUDENT and age < 16:
            raise UnprocessableError("Student volunteers must be 16 or older.", code="AGE_NOT_ELIGIBLE")
        if age < 18:
            if not profile.guardian_consent or not profile.guardian_contact or profile.institution_id is None:
                raise UnprocessableError(
                    "Guardian consent, guardian contact and institution are required for minors.",
                    code="GUARDIAN_CONSENT_REQUIRED",
                )
            verification.guardian_consent = True
            verification.guardian_contact = profile.guardian_contact
        if profile.volunteer_type == VolunteerType.STUDENT and profile.institution_id is None:
            raise UnprocessableError("Student volunteers must select an institution.", code="INSTITUTION_REQUIRED")
        verification.volunteer_type = profile.volunteer_type
        verification.institution_id = profile.institution_id

    verification.status = VerificationStatus.PENDING
    verification.submitted_at = utcnow()
    verification.reviewed_at = None
    verification.reviewed_by_id = None
    verification.decision_reason = None
    db.flush()

    record_audit(
        db,
        "verification.submitted",
        actor=account,
        entity_type="identity_verification",
        entity_id=verification.id,
        details={"role": account.role.value, "documents": len(completed_docs)},
    )
    create_notification(
        db,
        account.id,
        "verification.submitted",
        "Verification submitted",
        "Your documents were submitted securely and are now awaiting review.",
        data={"verification_id": str(verification.id), "status": verification.status.value},
    )
    notify_admins(
        db,
        "admin.verification_pending",
        "New verification pending review",
        f"{account.full_name} ({account.role.value}) submitted identity verification.",
        data={"verification_id": str(verification.id)},
    )
    # Institution reviewers scoped to the student's institution are also notified.
    if verification.role == AccountRole.VOLUNTEER and verification.institution_id is not None:
        reviewers = db.scalars(
            select(Account).where(
                Account.role == AccountRole.INSTITUTION_REVIEWER,
                Account.status == AccountStatus.ACTIVE,
                Account.institution_id == verification.institution_id,
            )
        ).all()
        for reviewer in reviewers:
            create_notification(
                db,
                reviewer.id,
                "admin.verification_pending",
                "Student verification awaiting your review",
                f"{account.full_name} submitted student verification for your institution.",
                data={"verification_id": str(verification.id)},
            )
    return verification


# ── Reviewer / admin side ───────────────────────────────────────
def _assert_reviewer_scope(reviewer: Account, verification: IdentityVerification) -> None:
    if reviewer.role == AccountRole.ADMIN:
        return
    if reviewer.role != AccountRole.INSTITUTION_REVIEWER:
        raise ForbiddenError("Reviewer access only.", code="ROLE_FORBIDDEN")
    if (
        verification.role != AccountRole.VOLUNTEER
        or verification.volunteer_type != VolunteerType.STUDENT
        or verification.institution_id is None
        or verification.institution_id != reviewer.institution_id
    ):
        raise ForbiddenError(
            "Institution reviewers may only review student verifications for their own institution.",
            code="REVIEWER_OUT_OF_SCOPE",
        )


def list_verifications(
    db: Session,
    reviewer: Account,
    *,
    status: VerificationStatus | None,
    page: int,
    page_size: int,
) -> tuple[list[tuple[IdentityVerification, Account, str | None]], int]:
    if reviewer.role not in (AccountRole.ADMIN, AccountRole.INSTITUTION_REVIEWER):
        raise ForbiddenError("Reviewer access only.", code="ROLE_FORBIDDEN")
    filters = []
    if status is not None:
        filters.append(IdentityVerification.status == status)
    if reviewer.role == AccountRole.INSTITUTION_REVIEWER:
        filters.extend(
            [
                IdentityVerification.role == AccountRole.VOLUNTEER,
                IdentityVerification.volunteer_type == VolunteerType.STUDENT,
                IdentityVerification.institution_id == reviewer.institution_id,
            ]
        )
    base = select(IdentityVerification).where(*filters)
    total = int(db.scalar(select(func.count()).select_from(base.subquery())) or 0)
    rows = db.scalars(
        base.order_by(IdentityVerification.created_at.asc(), IdentityVerification.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    results: list[tuple[IdentityVerification, Account, str | None]] = []
    for verification in rows:
        applicant = db.get(Account, verification.account_id)
        institution = db.get(Institution, verification.institution_id) if verification.institution_id else None
        if applicant is not None:
            results.append((verification, applicant, institution.name if institution else None))
    return results, total


def get_verification_for_review(
    db: Session, reviewer: Account, verification_id: uuid.UUID
) -> tuple[IdentityVerification, Account, str | None]:
    verification = db.get(IdentityVerification, verification_id)
    if verification is None:
        raise NotFoundError("Verification not found.", code="VERIFICATION_NOT_FOUND")
    _assert_reviewer_scope(reviewer, verification)
    applicant = db.get(Account, verification.account_id)
    if applicant is None:
        raise NotFoundError("Applicant not found.", code="APPLICANT_NOT_FOUND")
    institution = db.get(Institution, verification.institution_id) if verification.institution_id else None
    return verification, applicant, institution.name if institution else None


def issue_document_download_url(
    db: Session, reviewer: Account, verification_id: uuid.UUID, document_id: uuid.UUID
) -> tuple[str, int]:
    verification, applicant, _ = get_verification_for_review(db, reviewer, verification_id)
    document = db.get(VerificationDocument, document_id)
    if document is None or document.verification_id != verification.id:
        raise NotFoundError("Document not found.", code="DOCUMENT_NOT_FOUND")
    if document.uploaded_at is None:
        raise ConflictError("Document upload was never completed.", code="DOCUMENT_NOT_UPLOADED")
    settings = get_settings()
    storage = get_storage()
    url = storage.create_download_url(
        document.storage_key, settings.DOWNLOAD_URL_TTL_SECONDS, filename=document.original_filename
    )
    record_audit(
        db,
        "verification.document_viewed",
        actor=reviewer,
        entity_type="verification_document",
        entity_id=document.id,
        details={"verification_id": str(verification.id), "applicant_id": str(applicant.id)},
    )
    return url, settings.DOWNLOAD_URL_TTL_SECONDS


def decide_verification(
    db: Session, reviewer: Account, verification_id: uuid.UUID, decision: str, reason: str | None
) -> IdentityVerification:
    verification = db.scalar(
        select(IdentityVerification).where(IdentityVerification.id == verification_id).with_for_update()
    )
    if verification is None:
        raise NotFoundError("Verification not found.", code="VERIFICATION_NOT_FOUND")
    _assert_reviewer_scope(reviewer, verification)
    if verification.status != VerificationStatus.PENDING:
        raise ConflictError("Only pending verifications can be decided.", code="INVALID_STATUS")

    applicant = db.get(Account, verification.account_id)
    if applicant is None:
        raise NotFoundError("Applicant not found.", code="APPLICANT_NOT_FOUND")

    now = utcnow()
    reason_clean = (reason or "").strip()
    if decision == "approve":
        if not any(document_is_acceptable(d) for d in verification.documents):
            raise ConflictError(
                "At least one scanned, acceptable document is required before approval.",
                code="NO_VALID_DOCUMENTS",
            )
        if verification.role == AccountRole.VOLUNTEER:
            profile = db.get(VolunteerProfile, verification.account_id)
            if profile is None:
                raise ConflictError("Volunteer profile missing.", code="PROFILE_MISSING")
            age = volunteer_age(profile)
            if age is None:
                raise ConflictError("Volunteer date of birth missing.", code="DOB_REQUIRED")
            if profile.volunteer_type == VolunteerType.ADULT and age < 18:
                raise ConflictError("Adult volunteer must be at least 18.", code="AGE_NOT_ELIGIBLE")
            if profile.volunteer_type == VolunteerType.STUDENT and age < 16:
                raise ConflictError("Student volunteer must be at least 16.", code="AGE_NOT_ELIGIBLE")
            if age < 18:
                if not (profile.guardian_consent and profile.guardian_contact and profile.institution_id):
                    raise ConflictError(
                        "Minor volunteer requires guardian consent, guardian contact and institution.",
                        code="GUARDIAN_CONSENT_REQUIRED",
                    )
                verification.guardian_consent = True
            if profile.volunteer_type == VolunteerType.STUDENT and profile.institution_id is None:
                raise ConflictError("Student volunteer requires an institution.", code="INSTITUTION_REQUIRED")
            if profile.volunteer_code is None:
                profile.volunteer_code = generate_volunteer_code(db)
        from app.services.settings import get_setting

        verification.status = VerificationStatus.APPROVED
        verification.decision_reason = reason_clean or "Approved"
        verification.reviewed_at = now
        verification.reviewed_by_id = reviewer.id
        verification.expires_at = now + timedelta(days=int(get_setting(db, "verification_validity_days")))
        notif_type = "verification.approved"
        title = "Verification approved"
        body = "Your identity verification has been approved. You can now use HelpX fully."
    elif decision == "reject":
        verification.status = VerificationStatus.REJECTED
        verification.decision_reason = reason_clean
        verification.reviewed_at = now
        verification.reviewed_by_id = reviewer.id
        verification.expires_at = None
        notif_type = "verification.rejected"
        title = "Verification rejected"
        body = f"Your verification was rejected. Reason: {reason_clean}"
    elif decision == "request_resubmission":
        verification.status = VerificationStatus.RESUBMISSION_REQUESTED
        verification.decision_reason = reason_clean
        verification.reviewed_at = now
        verification.reviewed_by_id = reviewer.id
        verification.expires_at = None
        notif_type = "verification.resubmission_requested"
        title = "More information needed"
        body = f"Please resubmit your verification. Reviewer note: {reason_clean}"
    else:
        raise BadRequestError("Unknown verification decision.", code="INVALID_DECISION")

    db.flush()
    record_admin_action(
        db,
        reviewer,
        f"verification.{decision}",
        "identity_verification",
        verification.id,
        reason=reason_clean,
        details={"applicant_id": str(applicant.id), "role": verification.role.value},
    )
    create_notification(
        db,
        applicant.id,
        notif_type,
        title,
        body,
        data={"verification_id": str(verification.id), "status": verification.status.value},
    )
    return verification


def revoke_verification(db: Session, admin: Account, verification_id: uuid.UUID, reason: str) -> IdentityVerification:
    if admin.role != AccountRole.ADMIN:
        raise ForbiddenError("Only administrators can revoke a verification.", code="ROLE_FORBIDDEN")
    verification = db.scalar(
        select(IdentityVerification).where(IdentityVerification.id == verification_id).with_for_update()
    )
    if verification is None:
        raise NotFoundError("Verification not found.", code="VERIFICATION_NOT_FOUND")
    if verification.status != VerificationStatus.APPROVED:
        raise ConflictError("Only approved verifications can be revoked.", code="INVALID_STATUS")
    verification.status = VerificationStatus.REVOKED
    verification.decision_reason = reason.strip()
    verification.reviewed_at = utcnow()
    verification.reviewed_by_id = admin.id
    if verification.role == AccountRole.VOLUNTEER:
        profile = db.get(VolunteerProfile, verification.account_id)
        if profile is not None:
            profile.is_available = False
            profile.sos_opt_in = False
    db.flush()
    record_admin_action(
        db, admin, "verification.revoked", "identity_verification", verification.id,
        reason=reason.strip(), details={"applicant_id": str(verification.account_id)},
    )
    create_notification(
        db,
        verification.account_id,
        "verification.revoked",
        "Verification revoked",
        f"Your verification has been revoked. Reason: {reason.strip()}",
        data={"verification_id": str(verification.id)},
    )
    return verification


# ── Qualifications ──────────────────────────────────────────────
def create_qualification(db: Session, account: Account, payload: QualificationCreateRequest) -> VolunteerQualification:
    if account.role != AccountRole.VOLUNTEER:
        raise ForbiddenError("Only volunteers can submit qualifications.", code="ROLE_FORBIDDEN")
    if payload.qualification_type not in QUALIFICATION_TYPES:
        raise UnprocessableError(
            "Unknown qualification type.", code="INVALID_QUALIFICATION_TYPE",
            details={"allowed": sorted(QUALIFICATION_TYPES.keys())},
        )
    now = utcnow()
    if payload.expires_at is not None:
        expires = payload.expires_at if payload.expires_at.tzinfo else payload.expires_at.replace(tzinfo=now.tzinfo)
        if expires <= now:
            raise UnprocessableError("Qualification expiry must be in the future.", code="INVALID_EXPIRY")
        payload = payload.model_copy(update={"expires_at": expires})
    pending_duplicate = db.scalar(
        select(VolunteerQualification.id).where(
            VolunteerQualification.volunteer_id == account.id,
            VolunteerQualification.qualification_type == payload.qualification_type,
            VolunteerQualification.status == QualificationStatus.PENDING,
        )
    )
    if pending_duplicate is not None:
        raise ConflictError("You already have a pending submission for this qualification.", code="QUALIFICATION_PENDING")
    qualification = VolunteerQualification(
        volunteer_id=account.id,
        qualification_type=payload.qualification_type,
        title=payload.title.strip(),
        issuing_body=(payload.issuing_body or "").strip() or None,
        expires_at=payload.expires_at,
        status=QualificationStatus.PENDING,
    )
    db.add(qualification)
    db.flush()
    record_audit(db, "qualification.submitted", actor=account, entity_type="volunteer_qualification", entity_id=qualification.id)
    notify_admins(
        db,
        "admin.qualification_pending",
        "Qualification awaiting review",
        f"{account.full_name} submitted {QUALIFICATION_TYPES[qualification.qualification_type]} for review.",
        data={"qualification_id": str(qualification.id)},
    )
    return qualification


def list_my_qualifications(db: Session, account: Account) -> list[VolunteerQualification]:
    return list(
        db.scalars(
            select(VolunteerQualification)
            .where(VolunteerQualification.volunteer_id == account.id)
            .order_by(VolunteerQualification.created_at.desc())
        ).all()
    )


def list_pending_qualifications(db: Session, admin: Account) -> list[VolunteerQualification]:
    if admin.role != AccountRole.ADMIN:
        raise ForbiddenError("Admin access only.", code="ROLE_FORBIDDEN")
    return list(
        db.scalars(
            select(VolunteerQualification)
            .where(VolunteerQualification.status == QualificationStatus.PENDING)
            .order_by(VolunteerQualification.created_at.asc())
        ).all()
    )


def review_qualification(
    db: Session, admin: Account, qualification_id: uuid.UUID, decision: str, note: str | None
) -> VolunteerQualification:
    if admin.role != AccountRole.ADMIN:
        raise ForbiddenError("Only administrators can review qualifications.", code="ROLE_FORBIDDEN")
    qualification = db.scalar(
        select(VolunteerQualification).where(VolunteerQualification.id == qualification_id).with_for_update()
    )
    if qualification is None:
        raise NotFoundError("Qualification not found.", code="QUALIFICATION_NOT_FOUND")
    if qualification.status != QualificationStatus.PENDING:
        raise ConflictError("Qualification was already reviewed.", code="ALREADY_REVIEWED")
    qualification.status = QualificationStatus.APPROVED if decision == "approve" else QualificationStatus.REJECTED
    qualification.reviewed_by_id = admin.id
    qualification.reviewed_at = utcnow()
    qualification.review_note = (note or "").strip() or None
    db.flush()
    record_admin_action(
        db, admin, f"qualification.{decision}", "volunteer_qualification", qualification.id,
        reason=note or "", details={"volunteer_id": str(qualification.volunteer_id)},
    )
    create_notification(
        db,
        qualification.volunteer_id,
        "qualification.approved" if decision == "approve" else "qualification.rejected",
        "Qualification approved" if decision == "approve" else "Qualification rejected",
        (
            f"Your {QUALIFICATION_TYPES.get(qualification.qualification_type, qualification.qualification_type)} was verified."
            if decision == "approve"
            else f"Your qualification was not approved. {(note or '').strip()}"
        ),
        data={"qualification_id": str(qualification.id)},
    )
    return qualification


# ── Expiry sweeps (worker) ───────────────────────────────────────
def expire_verifications(db: Session, now=None) -> dict[str, int]:
    """Mark approved verifications/qualifications past their expiry date as EXPIRED."""
    now = now or utcnow()
    verifications = list(
        db.scalars(
            select(IdentityVerification).where(
                IdentityVerification.status == VerificationStatus.APPROVED,
                IdentityVerification.expires_at.is_not(None),
                IdentityVerification.expires_at <= now,
            )
        ).all()
    )
    for verification in verifications:
        verification.status = VerificationStatus.EXPIRED
        record_audit(
            db,
            "verification.expired",
            entity_type="identity_verification",
            entity_id=verification.id,
            details={"account_id": str(verification.account_id)},
        )
        create_notification(
            db,
            verification.account_id,
            "verification.expired",
            "Verification expired",
            "Your identity verification has expired. Please submit a fresh verification to keep helping.",
            data={"verification_id": str(verification.id)},
        )
    qualifications = list(
        db.scalars(
            select(VolunteerQualification).where(
                VolunteerQualification.status == QualificationStatus.APPROVED,
                VolunteerQualification.expires_at.is_not(None),
                VolunteerQualification.expires_at <= now,
            )
        ).all()
    )
    for qualification in qualifications:
        qualification.status = QualificationStatus.EXPIRED
        create_notification(
            db,
            qualification.volunteer_id,
            "qualification.expired",
            "Qualification expired",
            "One of your verified qualifications has expired and must be renewed.",
            data={"qualification_id": str(qualification.id)},
        )
    db.flush()
    return {"verifications_expired": len(verifications), "qualifications_expired": len(qualifications)}
