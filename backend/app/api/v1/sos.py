"""SOS alerting endpoints for citizens and eligible adult volunteers."""


import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import ActiveAccount, DbSession, RequireCitizen, RequireVolunteer, rate_limit
from app.schemas.sos import (
    SosAcknowledgeResponse,
    SosCreateRequest,
    SosRead,
    SosVolunteerAlertRead,
)
from app.services import sos as sos_service

router = APIRouter(prefix="/sos", tags=["sos"])
volunteer_router = APIRouter(prefix="/volunteer/sos", tags=["sos"])


# ── Citizen ─────────────────────────────────────────────────────
@router.post(
    "",
    response_model=SosRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(10, 60, "sos.create"))],
    summary="Raise an SOS alert (official emergency number is always shown)",
)
def create_sos(payload: SosCreateRequest, account: RequireCitizen, db: DbSession) -> SosRead:
    sos = sos_service.create_sos(db, account, payload)
    db.flush()
    return sos_service.sos_to_read(db, sos, for_owner=True)


@router.get("/me", response_model=list[SosRead])
def my_sos(account: RequireCitizen, db: DbSession) -> list[SosRead]:
    return [sos_service.sos_to_read(db, row, for_owner=True) for row in sos_service.list_my_sos(db, account)]


@router.get("/{sos_id}", response_model=SosRead)
def get_sos(sos_id: uuid.UUID, account: RequireCitizen, db: DbSession) -> SosRead:
    sos = sos_service.get_sos_for_owner(db, account, sos_id)
    return sos_service.sos_to_read(db, sos, for_owner=True)


@router.post("/{sos_id}/cancel", response_model=SosRead)
def cancel_sos(sos_id: uuid.UUID, account: RequireCitizen, db: DbSession) -> SosRead:
    sos = sos_service.cancel_sos(db, account, sos_id)
    return sos_service.sos_to_read(db, sos, for_owner=True)


# ── Volunteer ───────────────────────────────────────────────────
@volunteer_router.get("/alerts", response_model=list[SosVolunteerAlertRead])
def my_alerts(
    account: RequireVolunteer,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[SosVolunteerAlertRead]:
    pairs = sos_service.list_volunteer_alerts(db, account, limit=limit)
    return [sos_service.volunteer_alert_read(db, recipient, sos) for recipient, sos in pairs]


@volunteer_router.get("/alerts/{recipient_id}", response_model=SosVolunteerAlertRead)
def alert_detail(recipient_id: uuid.UUID, account: RequireVolunteer, db: DbSession) -> SosVolunteerAlertRead:
    recipient, sos = sos_service.get_volunteer_alert(db, account, recipient_id)
    return sos_service.volunteer_alert_read(db, recipient, sos)


@router.post(
    "/recipients/{recipient_id}/acknowledge",
    response_model=SosAcknowledgeResponse,
    dependencies=[Depends(rate_limit(30, 60, "sos.acknowledge"))],
)
def acknowledge_alert(recipient_id: uuid.UUID, account: ActiveAccount, db: DbSession) -> SosAcknowledgeResponse:
    recipient, sos = sos_service.acknowledge_alert(db, account, recipient_id)
    return SosAcknowledgeResponse(
        recipient_id=recipient.id,
        status=recipient.status,
        acknowledged_at=recipient.acknowledged_at,
        sos_event_id=sos.id,
        sos_status=sos.status,
        message=(
            f"You acknowledged this SOS. The citizen can now see your name. "
            f"If you are on scene or need emergency services, call {sos.official_emergency_number}."
        ),
    )
