"""Identity verification, document uploads and volunteer qualifications."""


import uuid

from fastapi import APIRouter, Depends, status

from app.api.deps import ActiveAccount, DbSession, rate_limit
from app.schemas.verification import (
    DocumentRead,
    DocumentUploadRequest,
    DocumentUploadTicketResponse,
    QualificationCreateRequest,
    QualificationRead,
    VerificationCreateRequest,
    VerificationRead,
)
from app.services import verifications as verification_service

router = APIRouter(prefix="/verifications", tags=["verifications"])
qualifications_router = APIRouter(prefix="/volunteer/qualifications", tags=["verifications"])


# ── Applicant-facing ────────────────────────────────────────────
@router.get("/me", response_model=VerificationRead | None, summary="My latest verification application")
def my_verification(account: ActiveAccount, db: DbSession):
    return verification_service.get_my_verification(db, account)


@router.post(
    "/me",
    response_model=VerificationRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(20, 60, "verification.create"))],
)
def create_or_update(
    account: ActiveAccount, db: DbSession, payload: VerificationCreateRequest | None = None
):
    payload = payload or VerificationCreateRequest()
    return verification_service.create_or_update_verification(db, account, payload)


@router.post(
    "/{verification_id}/documents/upload-url",
    response_model=DocumentUploadTicketResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(30, 60, "verification.document_upload"))],
)
def document_upload_url(
    verification_id: uuid.UUID, payload: DocumentUploadRequest, account: ActiveAccount, db: DbSession
) -> DocumentUploadTicketResponse:
    document, ticket = verification_service.create_document_upload(db, account, verification_id, payload)
    return DocumentUploadTicketResponse(
        document_id=document.id,
        upload_url=ticket.url,
        method=ticket.method,
        headers=ticket.headers,
        expires_in=ticket.expires_in,
    )


@router.post(
    "/documents/{document_id}/complete",
    response_model=DocumentRead,
    dependencies=[Depends(rate_limit(30, 60, "verification.document_complete"))],
)
def complete_document(document_id: uuid.UUID, account: ActiveAccount, db: DbSession):
    return verification_service.complete_document_upload(db, account, document_id)


@router.post(
    "/{verification_id}/submit",
    response_model=VerificationRead,
    dependencies=[Depends(rate_limit(20, 60, "verification.submit"))],
)
def submit(verification_id: uuid.UUID, account: ActiveAccount, db: DbSession):
    return verification_service.submit_verification(db, account, verification_id)


# ── Volunteer qualifications ────────────────────────────────────
@qualifications_router.get("", response_model=list[QualificationRead])
def my_qualifications(account: ActiveAccount, db: DbSession):
    return verification_service.list_my_qualifications(db, account)


@qualifications_router.post(
    "",
    response_model=QualificationRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(20, 60, "qualification.create"))],
)
def create_qualification(payload: QualificationCreateRequest, account: ActiveAccount, db: DbSession):
    return verification_service.create_qualification(db, account, payload)
