"""Citizen help-request lifecycle endpoints."""


import uuid
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import ActiveAccount, DbSession, PaginationDep, rate_limit
from app.core.errors import ConflictError, ForbiddenError
from app.models.enums import AccountRole, RequestStatus
from app.models.requests import TaskFeedback
from app.schemas.common import Page
from app.schemas.request import (
    AssignmentRead,
    DisputeCreateRequest,
    DisputeRead,
    FeedbackCreateRequest,
    FeedbackRead,
    OfferForCitizenRead,
    OfferRead,
    RequestDetailRead,
    RequestEventRead,
    RequestRead,
    RequestUpdateRequest,
    RequestCreateRequest,
    SelectVolunteerRequest,
    VolunteerPublicRead,
)
from app.services import requests as request_service
from app.services.assignments import volunteer_public
from app.services.presenters import request_detail_read, request_read

router = APIRouter(prefix="/requests", tags=["requests"])

_FEED_ORDER = {"low": 0, "medium": 1, "high": 2}


class CancelRequestBody(BaseModel):
    model_config = {"extra": "forbid"}

    reason: str | None = Field(default=None, max_length=300)


class SelectVolunteerResponse(BaseModel):
    assignment: AssignmentRead
    request: RequestDetailRead


class CompletionConfirmResponse(BaseModel):
    message: str
    request: RequestDetailRead
    points_awarded: int
    badges_awarded: list[str] = Field(default_factory=list)


# ── Create / update / submit / cancel ───────────────────────────
@router.post(
    "",
    response_model=RequestDetailRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(20, 60, "requests.create"))],
)
def create_request(payload: RequestCreateRequest, account: ActiveAccount, db: DbSession) -> RequestDetailRead:
    if account.role != AccountRole.CITIZEN:
        raise ForbiddenError("Only citizen accounts can create requests.", code="ROLE_FORBIDDEN")
    request = request_service.create_request(db, account, payload)
    db.flush()
    db.refresh(request)
    return request_detail_read(db, request)


@router.get("", response_model=Page[RequestRead])
def list_my_requests(
    account: ActiveAccount,
    db: DbSession,
    pagination: PaginationDep,
    status_filter: Annotated[RequestStatus | None, Query(alias="status")] = None,
) -> Page[RequestRead]:
    if account.role != AccountRole.CITIZEN:
        raise ForbiddenError("Only citizen accounts have personal requests.", code="ROLE_FORBIDDEN")
    items, total = request_service.list_my_requests(
        db, account, status=status_filter, page=pagination.page, page_size=pagination.page_size
    )
    return Page(
        items=[request_read(db, item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )


def _require_owner_party(account) -> None:
    if account.role not in (AccountRole.CITIZEN, AccountRole.VOLUNTEER):
        raise ForbiddenError("This action is only available to citizens and volunteers.", code="ROLE_FORBIDDEN")


@router.get("/{request_id}", response_model=RequestDetailRead)
def get_request(request_id: uuid.UUID, account: ActiveAccount, db: DbSession) -> RequestDetailRead:
    if account.role != AccountRole.CITIZEN:
        raise ForbiddenError("Only the requesting citizen can view this endpoint.", code="ROLE_FORBIDDEN")
    request = request_service.get_my_request(db, account, request_id)
    return request_detail_read(db, request)


@router.patch("/{request_id}", response_model=RequestDetailRead)
def update_request(
    request_id: uuid.UUID, payload: RequestUpdateRequest, account: ActiveAccount, db: DbSession
) -> RequestDetailRead:
    if account.role != AccountRole.CITIZEN:
        raise ForbiddenError("Only the requesting citizen can edit this request.", code="ROLE_FORBIDDEN")
    request = request_service.update_request(db, account, request_id, payload)
    return request_detail_read(db, request)


@router.post("/{request_id}/submit", response_model=RequestDetailRead)
def submit_request(request_id: uuid.UUID, account: ActiveAccount, db: DbSession) -> RequestDetailRead:
    if account.role != AccountRole.CITIZEN:
        raise ForbiddenError("Only the requesting citizen can submit this request.", code="ROLE_FORBIDDEN")
    request = request_service.submit_request(db, account, request_id)
    return request_detail_read(db, request)


@router.post("/{request_id}/cancel", response_model=RequestDetailRead)
def cancel_request(
    request_id: uuid.UUID,
    account: ActiveAccount,
    db: DbSession,
    payload: Annotated[CancelRequestBody | None, Body()] = None,
) -> RequestDetailRead:
    if account.role != AccountRole.CITIZEN:
        raise ForbiddenError("Only the requesting citizen can cancel this request.", code="ROLE_FORBIDDEN")
    request = request_service.cancel_request(db, account, request_id, payload.reason if payload else None)
    return request_detail_read(db, request)


# ── Offers & volunteer selection ────────────────────────────────
@router.get("/{request_id}/offers", response_model=list[OfferForCitizenRead])
def list_offers(request_id: uuid.UUID, account: ActiveAccount, db: DbSession) -> list[OfferForCitizenRead]:
    if account.role != AccountRole.CITIZEN:
        raise ForbiddenError("Only the requesting citizen can view offers.", code="ROLE_FORBIDDEN")
    offers = request_service.list_offers_for_owner(db, account, request_id)
    result: list[OfferForCitizenRead] = []
    for offer in offers:
        base = OfferRead.model_validate(offer)
        result.append(
            OfferForCitizenRead(
                **base.model_dump(), volunteer=volunteer_public(db, offer.volunteer_id)
            )
        )
    return result


@router.post("/{request_id}/select-volunteer", response_model=SelectVolunteerResponse, status_code=status.HTTP_201_CREATED)
def select_volunteer(
    request_id: uuid.UUID, payload: SelectVolunteerRequest, account: ActiveAccount, db: DbSession
) -> SelectVolunteerResponse:
    if account.role != AccountRole.CITIZEN:
        raise ForbiddenError("Only the requesting citizen can select a volunteer.", code="ROLE_FORBIDDEN")
    assignment = request_service.select_volunteer(db, account, request_id, payload.offer_id)
    request = request_service.get_my_request(db, account, request_id)
    return SelectVolunteerResponse(
        assignment=AssignmentRead.model_validate(assignment),
        request=request_detail_read(db, request),
    )


@router.post("/{request_id}/confirm-completion", response_model=CompletionConfirmResponse)
def confirm_completion(request_id: uuid.UUID, account: ActiveAccount, db: DbSession) -> CompletionConfirmResponse:
    if account.role != AccountRole.CITIZEN:
        raise ForbiddenError("Only the requesting citizen can confirm completion.", code="ROLE_FORBIDDEN")
    result = request_service.confirm_completion(db, account, request_id)
    request = request_service.get_my_request(db, account, request_id)
    award = result.get("award")
    badges = result.get("badges") or []
    return CompletionConfirmResponse(
        message="Task completion confirmed. Thank you for keeping HelpX safe.",
        request=request_detail_read(db, request),
        points_awarded=award.points if award is not None else 0,
        badges_awarded=[badge.name for badge in badges],
    )


# ── Feedback ────────────────────────────────────────────────────
@router.post("/{request_id}/feedback", response_model=FeedbackRead, status_code=status.HTTP_201_CREATED)
def submit_feedback(
    request_id: uuid.UUID, payload: FeedbackCreateRequest, account: ActiveAccount, db: DbSession
) -> FeedbackRead:
    if account.role != AccountRole.CITIZEN:
        raise ForbiddenError("Only the requesting citizen can leave feedback.", code="ROLE_FORBIDDEN")
    feedback, _bonus = request_service.submit_feedback(db, account, request_id, payload)
    return FeedbackRead.model_validate(feedback)


@router.get("/{request_id}/feedback", response_model=FeedbackRead)
def get_feedback(request_id: uuid.UUID, account: ActiveAccount, db: DbSession) -> FeedbackRead:
    if account.role != AccountRole.CITIZEN:
        raise ForbiddenError("Only the requesting citizen can view feedback.", code="ROLE_FORBIDDEN")
    request = request_service.get_my_request(db, account, request_id)
    feedback = db.scalar(
        select(TaskFeedback)
        .where(TaskFeedback.request_id == request.id)
        .order_by(TaskFeedback.created_at.desc())
    )
    if feedback is None:
        raise ConflictError("No feedback has been submitted for this request yet.", code="FEEDBACK_NOT_FOUND")
    return FeedbackRead.model_validate(feedback)


# ── Disputes & timeline ─────────────────────────────────────────
@router.post("/{request_id}/dispute", response_model=DisputeRead, status_code=status.HTTP_201_CREATED)
def open_dispute(
    request_id: uuid.UUID, payload: DisputeCreateRequest, account: ActiveAccount, db: DbSession
) -> DisputeRead:
    _require_owner_party(account)
    dispute = request_service.create_dispute(db, account, request_id, payload.reason)
    return DisputeRead.model_validate(dispute)


@router.get("/{request_id}/events", response_model=list[RequestEventRead])
def list_events(request_id: uuid.UUID, account: ActiveAccount, db: DbSession) -> list[RequestEventRead]:
    if account.role not in (AccountRole.CITIZEN, AccountRole.VOLUNTEER, AccountRole.ADMIN):
        raise ForbiddenError("Not allowed.", code="ROLE_FORBIDDEN")
    events = request_service.request_events(db, account, request_id)
    return [RequestEventRead.model_validate(event) for event in events]
