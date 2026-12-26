"""Volunteer profile, discovery feed, offers, assigned tasks, proofs and points."""


import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select

from app.api.deps import DbSession, PaginationDep, RequireVolunteer, rate_limit
from app.core.errors import ForbiddenError
from app.models.rewards import VolunteerAchievement, VolunteerCertificate
from app.models.volunteer import VolunteerAvailabilitySlot
from app.schemas.common import Page
from app.schemas.request import (
    CancelAssignmentRequest,
    CompleteTaskRequest,
    NearbyRequestDetailRead,
    NearbyRequestRead,
    OfferCreateRequest,
    OfferRead,
    ProofRead,
    ProofUploadRequest,
    ProofUploadTicketResponse,
    TaskRead,
)
from app.schemas.rewards import (
    BadgeRead,
    EarnedBadgeRead,
    LeaderboardEntryRead,
    LeaderboardRead,
    PointTransactionRead,
    PointsSummaryRead,
)
from app.schemas.taxonomy import SkillRead
from app.schemas.volunteer import (
    AvailabilitySlotRead,
    AvailabilitySlotsReplaceRequest,
    LocationUpdateRequest,
    LocationUpdateResponse,
    SkillsUpdateRequest,
    VolunteerProfileRead,
    VolunteerProfileUpdateRequest,
)
from app.services import assignments as assignment_service
from app.services import points as points_service

router = APIRouter(prefix="/volunteer", tags=["volunteer"])


def _slot_read(row: VolunteerAvailabilitySlot) -> AvailabilitySlotRead:
    start = row.start_time.strftime("%H:%M") if hasattr(row.start_time, "strftime") else str(row.start_time)[:5]
    end = row.end_time.strftime("%H:%M") if hasattr(row.end_time, "strftime") else str(row.end_time)[:5]
    return AvailabilitySlotRead(id=row.id, weekday=row.weekday, start_time=start, end_time=end)


# ── Profile ─────────────────────────────────────────────────────
@router.get("/profile", response_model=VolunteerProfileRead)
def get_profile(account: RequireVolunteer, db: DbSession) -> VolunteerProfileRead:
    return assignment_service.build_volunteer_profile_read(db, account)


@router.patch("/profile", response_model=VolunteerProfileRead)
def update_profile(
    payload: VolunteerProfileUpdateRequest, account: RequireVolunteer, db: DbSession
) -> VolunteerProfileRead:
    assignment_service.update_volunteer_profile(db, account, payload)
    db.flush()
    return assignment_service.build_volunteer_profile_read(db, account)


@router.put("/skills", response_model=list[SkillRead])
def set_skills(payload: SkillsUpdateRequest, account: RequireVolunteer, db: DbSession) -> list[SkillRead]:
    skills = assignment_service.set_volunteer_skills(db, account, payload.skill_codes)
    return [SkillRead.model_validate(skill) for skill in sorted(skills, key=lambda s: s.name)]


@router.get("/availability", response_model=list[AvailabilitySlotRead])
def get_availability(account: RequireVolunteer, db: DbSession) -> list[AvailabilitySlotRead]:
    return [_slot_read(row) for row in assignment_service.list_availability(db, account)]


@router.put("/availability", response_model=list[AvailabilitySlotRead])
def put_availability(
    payload: AvailabilitySlotsReplaceRequest, account: RequireVolunteer, db: DbSession
) -> list[AvailabilitySlotRead]:
    rows = assignment_service.replace_availability(db, account, payload.slots)
    return [_slot_read(row) for row in rows]


@router.put("/location", response_model=LocationUpdateResponse)
def put_location(
    payload: LocationUpdateRequest, account: RequireVolunteer, db: DbSession
) -> LocationUpdateResponse:
    profile = assignment_service.update_location(db, account, payload.latitude, payload.longitude)
    return LocationUpdateResponse(
        latitude=profile.current_lat,
        longitude=profile.current_lng,
        location_updated_at=profile.location_updated_at,
    )


# ── Nearby requests & offers ────────────────────────────────────
@router.get(
    "/requests/nearby",
    response_model=Page[NearbyRequestRead],
    dependencies=[Depends(rate_limit(120, 60, "volunteer.feed"))],
)
def nearby_requests(
    account: RequireVolunteer, db: DbSession, pagination: PaginationDep
) -> Page[NearbyRequestRead]:
    results, total = assignment_service.nearby_requests(
        db, account, page=pagination.page, page_size=pagination.page_size
    )
    return Page(
        items=[item for item, _eligibility, _offer in results],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )


@router.get("/requests/{request_id}", response_model=NearbyRequestDetailRead)
def nearby_request_detail(request_id: uuid.UUID, account: RequireVolunteer, db: DbSession) -> NearbyRequestDetailRead:
    detail, _request = assignment_service.nearby_request_detail(db, account, request_id)
    return detail


@router.post(
    "/requests/{request_id}/offers",
    response_model=OfferRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(30, 60, "volunteer.offer"))],
)
def create_offer(
    request_id: uuid.UUID, payload: OfferCreateRequest, account: RequireVolunteer, db: DbSession
) -> OfferRead:
    offer = assignment_service.create_offer(db, account, request_id, payload.message)
    return OfferRead.model_validate(offer)


@router.delete("/offers/{offer_id}", response_model=OfferRead)
def withdraw_offer(offer_id: uuid.UUID, account: RequireVolunteer, db: DbSession) -> OfferRead:
    offer = assignment_service.withdraw_offer(db, account, offer_id)
    return OfferRead.model_validate(offer)


# ── Tasks ───────────────────────────────────────────────────────
@router.get("/tasks", response_model=Page[TaskRead])
def list_tasks(
    account: RequireVolunteer,
    db: DbSession,
    pagination: PaginationDep,
    active: Annotated[bool | None, Query(description="true = active only, false = past only")] = None,
) -> Page[TaskRead]:
    items, total = assignment_service.list_tasks(
        db, account, active=active, page=pagination.page, page_size=pagination.page_size
    )
    return Page(
        items=[assignment_service.task_read_model(db, item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )


@router.get("/tasks/{assignment_id}", response_model=TaskRead)
def get_task(assignment_id: uuid.UUID, account: RequireVolunteer, db: DbSession) -> TaskRead:
    assignment = assignment_service.get_task(db, account, assignment_id)
    return assignment_service.task_read_model(db, assignment)


@router.post("/tasks/{assignment_id}/start", response_model=TaskRead)
def start_task(assignment_id: uuid.UUID, account: RequireVolunteer, db: DbSession) -> TaskRead:
    assignment = assignment_service.start_task(db, account, assignment_id)
    return assignment_service.task_read_model(db, db.get(type(assignment), assignment.id))


@router.post(
    "/tasks/{assignment_id}/proofs/upload-url",
    response_model=ProofUploadTicketResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(30, 60, "task.proof_upload"))],
)
def proof_upload_url(
    assignment_id: uuid.UUID, payload: ProofUploadRequest, account: RequireVolunteer, db: DbSession
) -> ProofUploadTicketResponse:
    proof, ticket, expires_in = assignment_service.create_proof_upload(db, account, assignment_id, payload)
    return ProofUploadTicketResponse(
        proof_id=proof.id,
        upload_url=ticket.url,
        method=ticket.method,
        headers=ticket.headers,
        expires_in=expires_in,
    )


@router.post("/tasks/{assignment_id}/proofs/{proof_id}/complete", response_model=ProofRead)
def complete_proof(
    assignment_id: uuid.UUID, proof_id: uuid.UUID, account: RequireVolunteer, db: DbSession
) -> ProofRead:
    proof = assignment_service.complete_proof_upload(db, account, proof_id)
    if proof.assignment_id != assignment_id:
        raise ForbiddenError("Proof does not belong to this task.", code="PROOF_ASSIGNMENT_MISMATCH")
    read = ProofRead.model_validate(proof)
    read.url = assignment_service.proof_download_url(db, proof)
    return read


@router.post("/tasks/{assignment_id}/finish", response_model=TaskRead)
def finish_task(
    assignment_id: uuid.UUID, payload: CompleteTaskRequest, account: RequireVolunteer, db: DbSession
) -> TaskRead:
    assignment_service.finish_task(db, account, assignment_id, payload.note)
    assignment = assignment_service.get_task(db, account, assignment_id)
    return assignment_service.task_read_model(db, assignment)


@router.post("/tasks/{assignment_id}/cancel", response_model=TaskRead)
def cancel_task(
    assignment_id: uuid.UUID, payload: CancelAssignmentRequest, account: RequireVolunteer, db: DbSession
) -> TaskRead:
    assignment_service.cancel_task(db, account, assignment_id, payload.reason)
    assignment = assignment_service.get_task(db, account, assignment_id)
    return assignment_service.task_read_model(db, assignment)


# ── Points, badges, leaderboard ─────────────────────────────────
@router.get("/points", response_model=PointsSummaryRead)
def my_points(account: RequireVolunteer, db: DbSession) -> PointsSummaryRead:
    profile = assignment_service.get_profile(db, account)
    achievements = db.scalars(
        select(VolunteerAchievement)
        .where(VolunteerAchievement.volunteer_id == account.id)
        .order_by(VolunteerAchievement.awarded_at.asc())
    ).all()
    certificates_count = int(
        db.scalar(
            select(func.count(VolunteerCertificate.id)).where(VolunteerCertificate.volunteer_id == account.id)
        )
        or 0
    )
    txns, _total = points_service.list_transactions(db, account.id, page=1, page_size=10)
    return PointsSummaryRead(
        balance=points_service.get_balance(db, account.id),
        lifetime_earned=points_service.get_lifetime_earned(db, account.id),
        completed_tasks=profile.completed_tasks_count,
        active_tasks=assignment_service.active_task_count(db, account.id),
        badges=[
            EarnedBadgeRead(badge=BadgeRead.model_validate(a.badge), awarded_at=a.awarded_at)
            for a in achievements
            if a.badge is not None
        ],
        certificates_count=certificates_count,
        recent_transactions=[PointTransactionRead.model_validate(t) for t in txns],
    )


@router.get(
    "/leaderboard",
    response_model=LeaderboardRead,
    dependencies=[Depends(rate_limit(60, 60, "volunteer.leaderboard"))],
)
def leaderboard(db: DbSession, limit: Annotated[int, Query(ge=1, le=100)] = 50) -> LeaderboardRead:
    entries = points_service.leaderboard(db, limit=limit)
    return LeaderboardRead(
        entries=[
            LeaderboardEntryRead(
                rank=entry.rank,
                display_name=entry.display_name,
                points=entry.points,
                completed_tasks=entry.completed_tasks,
                volunteer_code=entry.volunteer_code,
            )
            for entry in entries
        ]
    )
