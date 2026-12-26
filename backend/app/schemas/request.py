"""Help request, offer, assignment, proof, feedback and dispute schemas."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import (
    AssignmentStatus,
    DisputeOutcome,
    DisputeStatus,
    OfferStatus,
    PriorityTier,
    RequestStatus,
    ScanStatus,
    Urgency,
    WhenNeeded,
)
from app.schemas.ai import ClassificationRead
from app.schemas.common import ApproxLocationRead, ExactLocationRead, LocationInput, ORMModel
from app.schemas.taxonomy import CategoryRead


def _ensure_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class RequestCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=140)
    description: str = Field(min_length=10, max_length=2000)
    category_slug: str = Field(min_length=2, max_length=60)
    subcategory: str | None = Field(default=None, max_length=60)
    urgency: Urgency | None = None
    when_needed: WhenNeeded = WhenNeeded.IMMEDIATE
    scheduled_for: datetime | None = None
    additional_instructions: str | None = Field(default=None, max_length=1000)
    location: LocationInput
    submit: bool = True
    ai_classification_id: uuid.UUID | None = None

    @field_validator("title", "description", "additional_instructions")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("category_slug", "subcategory")
    @classmethod
    def _slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip().lower().replace(" ", "_").replace("-", "_")

    @field_validator("scheduled_for")
    @classmethod
    def _utc(cls, value: datetime | None) -> datetime | None:
        return _ensure_utc(value)

    @model_validator(mode="after")
    def _schedule_rules(self) -> "RequestCreateRequest":
        if self.when_needed == WhenNeeded.SCHEDULED:
            if self.scheduled_for is None:
                raise ValueError("scheduled_for is required when when_needed is 'scheduled'.")
        else:
            self.scheduled_for = None
        return self


class RequestUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=3, max_length=140)
    description: str | None = Field(default=None, min_length=10, max_length=2000)
    category_slug: str | None = Field(default=None, min_length=2, max_length=60)
    subcategory: str | None = Field(default=None, max_length=60)
    urgency: Urgency | None = None
    when_needed: WhenNeeded | None = None
    scheduled_for: datetime | None = None
    additional_instructions: str | None = Field(default=None, max_length=1000)
    location: LocationInput | None = None

    @field_validator("scheduled_for")
    @classmethod
    def _utc(cls, value: datetime | None) -> datetime | None:
        return _ensure_utc(value)

    @field_validator("category_slug", "subcategory")
    @classmethod
    def _slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip().lower().replace(" ", "_").replace("-", "_")

    @model_validator(mode="after")
    def _at_least_one(self) -> "RequestUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided.")
        return self


class RequestRead(ORMModel):
    id: uuid.UUID
    citizen_id: uuid.UUID
    title: str
    description: str
    category: CategoryRead | None = None
    subcategory: str | None = None
    priority_tier: PriorityTier
    urgency: Urgency
    status: RequestStatus
    when_needed: WhenNeeded
    scheduled_for: datetime | None = None
    additional_instructions: str | None = None
    public_area_label: str | None = None
    expires_at: datetime | None = None
    submitted_at: datetime | None = None
    completed_at: datetime | None = None
    canceled_at: datetime | None = None
    cancel_reason: str | None = None
    created_at: datetime
    updated_at: datetime
    offer_count: int = 0
    # Approximate by default; ExactLocationRead only for the owner / assigned volunteer / admin.
    location: ApproxLocationRead | ExactLocationRead | None = None
    ai_classification: ClassificationRead | None = None
    emergency_guidance: str | None = None


class RequestDetailRead(RequestRead):
    location: ApproxLocationRead | ExactLocationRead | None = None
    active_assignment_id: uuid.UUID | None = None
    active_volunteer: "VolunteerPublicRead | None" = None


class RequestEventRead(ORMModel):
    id: uuid.UUID
    request_id: uuid.UUID
    actor_id: uuid.UUID | None = None
    event_type: str
    payload: dict
    created_at: datetime


class VolunteerPublicRead(BaseModel):
    """Limited volunteer profile shown to citizens — no phone, address or documents."""

    account_id: uuid.UUID
    first_name: str
    volunteer_code: str | None = None
    volunteer_type: str | None = None
    is_minor: bool = False
    completed_tasks_count: int = 0
    avg_rating: float | None = None
    rating_count: int = 0
    verified_qualifications: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)


class RequesterDetailsRead(BaseModel):
    """Shown to the assigned volunteer after the citizen confirms them."""

    full_name: str
    age: int | None = None
    first_name: str


class OfferCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str | None = Field(default=None, max_length=500)


class OfferRead(ORMModel):
    id: uuid.UUID
    request_id: uuid.UUID
    volunteer_id: uuid.UUID
    message: str | None = None
    status: OfferStatus
    created_at: datetime
    responded_at: datetime | None = None


class OfferForCitizenRead(OfferRead):
    volunteer: VolunteerPublicRead | None = None


class SelectVolunteerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    offer_id: uuid.UUID


class AssignmentRead(ORMModel):
    id: uuid.UUID
    request_id: uuid.UUID
    volunteer_id: uuid.UUID
    offer_id: uuid.UUID | None = None
    status: AssignmentStatus
    assigned_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    completed_at: datetime | None = None
    canceled_at: datetime | None = None
    cancel_reason: str | None = None
    duration_minutes: int | None = None
    created_at: datetime
    updated_at: datetime


class ProofUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content_type: Literal["image/jpeg", "image/png", "image/webp"]
    filename: str | None = Field(default=None, max_length=255)
    size_bytes: int = Field(gt=0, le=10 * 1024 * 1024)
    caption: str | None = Field(default=None, max_length=200)


class ProofUploadTicketResponse(BaseModel):
    proof_id: uuid.UUID
    upload_url: str
    method: str = "PUT"
    headers: dict[str, str]
    expires_in: int


class ProofRead(ORMModel):
    id: uuid.UUID
    content_type: str
    size_bytes: int
    caption: str | None = None
    scan_status: ScanStatus
    created_at: datetime
    url: str | None = None  # short-lived signed download URL (when available)


class TaskRead(BaseModel):
    id: uuid.UUID
    request_id: uuid.UUID
    status: AssignmentStatus
    assigned_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    completed_at: datetime | None = None
    canceled_at: datetime | None = None
    cancel_reason: str | None = None
    duration_minutes: int | None = None
    request: RequestRead | None = None
    volunteer: VolunteerPublicRead | None = None
    requester: RequesterDetailsRead | None = None
    proofs: list[ProofRead] = Field(default_factory=list)
    feedback: "FeedbackRead | None" = None
    review: dict | None = None  # admin-only extra context


class CompleteTaskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(default=None, max_length=500)


class CancelAssignmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=5, max_length=500)


class FeedbackCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1000)
    safety_issue_flag: bool = False

    @field_validator("comment")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class FeedbackRead(ORMModel):
    id: uuid.UUID
    assignment_id: uuid.UUID
    request_id: uuid.UUID
    citizen_id: uuid.UUID
    rating: int
    comment: str | None = None
    safety_issue_flag: bool
    created_at: datetime


class DisputeCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=10, max_length=2000)

    @field_validator("reason")
    @classmethod
    def _strip(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 10:
            raise ValueError("Please describe the issue in at least 10 characters.")
        return cleaned


class DisputeResolveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome: DisputeOutcome
    resolution_note: str = Field(min_length=3, max_length=1000)


class DisputeRead(ORMModel):
    id: uuid.UUID
    request_id: uuid.UUID
    assignment_id: uuid.UUID | None = None
    raised_by_id: uuid.UUID
    reason: str
    status: DisputeStatus
    outcome: DisputeOutcome | None = None
    resolution_note: str | None = None
    resolved_by_id: uuid.UUID | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


# ── Volunteer feed schemas ──────────────────────────────────────
class EligibilityRead(BaseModel):
    eligible: bool
    reasons: list[str] = Field(default_factory=list)
    requirements: dict = Field(default_factory=dict)


class NearbyRequestRead(BaseModel):
    id: uuid.UUID
    title: str
    description: str
    category: CategoryRead | None = None
    subcategory: str | None = None
    priority_tier: PriorityTier
    urgency: Urgency
    when_needed: WhenNeeded
    scheduled_for: datetime | None = None
    approx_location: ApproxLocationRead | None = None
    distance_km: float
    required_skills: list[str] = Field(default_factory=list)
    required_qualifications: list[str] = Field(default_factory=list)
    posted_at: datetime | None = None
    expires_at: datetime | None = None
    my_offer_status: OfferStatus | None = None


class NearbyRequestDetailRead(NearbyRequestRead):
    eligibility: EligibilityRead
    my_offer: OfferRead | None = None


TaskRead.model_rebuild()
RequestDetailRead.model_rebuild()
