"""Safety reports, disputes (read side) and trusted contacts."""


import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import ActiveAccount, DbSession, rate_limit
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.models.account import TrustedContact
from app.models.enums import AccountRole
from app.schemas.common import MessageResponse
from app.schemas.safety import (
    SafetyReportCreateRequest,
    SafetyReportRead,
    TrustedContactCreateRequest,
    TrustedContactRead,
    TrustedContactUpdateRequest,
)
from app.schemas.request import DisputeRead
from app.services import safety as safety_service

router = APIRouter(tags=["safety"])


# ── Safety reports ──────────────────────────────────────────────
@router.post(
    "/safety/reports",
    response_model=SafetyReportRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(10, 60, "safety.report"))],
)
def create_report(
    payload: SafetyReportCreateRequest, account: ActiveAccount, db: DbSession
) -> SafetyReportRead:
    if account.role not in (AccountRole.CITIZEN, AccountRole.VOLUNTEER):
        raise ForbiddenError("Only citizens and volunteers can file safety reports.", code="ROLE_FORBIDDEN")
    report = safety_service.create_safety_report(db, account, payload)
    return SafetyReportRead.model_validate(report)


@router.get("/safety/reports/me", response_model=list[SafetyReportRead])
def my_reports(account: ActiveAccount, db: DbSession) -> list[SafetyReportRead]:
    return [SafetyReportRead.model_validate(r) for r in safety_service.list_my_reports(db, account)]


# ── Disputes ────────────────────────────────────────────────────
@router.get("/disputes/me", response_model=list[DisputeRead])
def my_disputes(account: ActiveAccount, db: DbSession) -> list[DisputeRead]:
    return [DisputeRead.model_validate(d) for d in safety_service.list_my_disputes(db, account)]


@router.get("/disputes/{dispute_id}", response_model=DisputeRead)
def get_dispute(dispute_id: uuid.UUID, account: ActiveAccount, db: DbSession) -> DisputeRead:
    dispute = safety_service.get_dispute_for_account(db, account, dispute_id)
    return DisputeRead.model_validate(dispute)


# ── Trusted contacts (for SOS notifications) ────────────────────
contacts_router = APIRouter(prefix="/trusted-contacts", tags=["safety"])

MAX_TRUSTED_CONTACTS = 5


def _clean_phone(value: str) -> str:
    return value.strip().replace(" ", "").replace("-", "")


@contacts_router.get("", response_model=list[TrustedContactRead])
def list_contacts(account: ActiveAccount, db: DbSession) -> list[TrustedContactRead]:
    rows = db.scalars(
        select(TrustedContact)
        .where(TrustedContact.account_id == account.id)
        .order_by(TrustedContact.created_at.asc())
    ).all()
    return [TrustedContactRead.model_validate(row) for row in rows]


@contacts_router.post("", response_model=TrustedContactRead, status_code=status.HTTP_201_CREATED)
def create_contact(
    payload: TrustedContactCreateRequest, account: ActiveAccount, db: DbSession
) -> TrustedContactRead:
    if account.role not in (AccountRole.CITIZEN, AccountRole.VOLUNTEER):
        raise ForbiddenError("Trusted contacts are available to citizens and volunteers.", code="ROLE_FORBIDDEN")
    count = int(
        db.scalar(select(func.count(TrustedContact.id)).where(TrustedContact.account_id == account.id)) or 0
    )
    if count >= MAX_TRUSTED_CONTACTS:
        raise ConflictError(
            f"At most {MAX_TRUSTED_CONTACTS} trusted contacts can be saved.", code="TRUSTED_CONTACT_LIMIT"
        )
    phone = _clean_phone(payload.phone)
    if phone == (account.phone or ""):
        raise ConflictError("You cannot add your own phone number as a trusted contact.", code="OWN_PHONE")
    contact = TrustedContact(
        account_id=account.id,
        name=" ".join(payload.name.strip().split()),
        phone=phone,
        relationship_label=(payload.relationship_label or "").strip()[:60] or None,
        notify_on_sos=payload.notify_on_sos,
    )
    db.add(contact)
    try:
        db.flush()
    except IntegrityError as exc:
        raise ConflictError("This phone number is already a trusted contact.", code="TRUSTED_CONTACT_EXISTS") from exc
    return TrustedContactRead.model_validate(contact)


def _load_contact(db: Session, account, contact_id: uuid.UUID) -> TrustedContact:
    contact = db.get(TrustedContact, contact_id)
    if contact is None or contact.account_id != account.id:
        raise NotFoundError("Trusted contact not found.", code="TRUSTED_CONTACT_NOT_FOUND")
    return contact


@contacts_router.patch("/{contact_id}", response_model=TrustedContactRead)
def update_contact(
    contact_id: uuid.UUID, payload: TrustedContactUpdateRequest, account: ActiveAccount, db: DbSession
) -> TrustedContactRead:
    contact = _load_contact(db, account, contact_id)
    fields = payload.model_fields_set
    if "name" in fields and payload.name is not None:
        contact.name = " ".join(payload.name.strip().split())
    if "relationship_label" in fields:
        contact.relationship_label = (payload.relationship_label or "").strip()[:60] or None
    if "notify_on_sos" in fields and payload.notify_on_sos is not None:
        contact.notify_on_sos = payload.notify_on_sos
    db.flush()
    return TrustedContactRead.model_validate(contact)


@contacts_router.delete("/{contact_id}", response_model=MessageResponse)
def delete_contact(contact_id: uuid.UUID, account: ActiveAccount, db: DbSession) -> MessageResponse:
    contact = _load_contact(db, account, contact_id)
    db.delete(contact)
    db.flush()
    return MessageResponse(message="Trusted contact removed.", code="TRUSTED_CONTACT_DELETED")
