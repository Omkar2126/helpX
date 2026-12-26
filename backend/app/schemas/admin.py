"""Admin dashboard, moderation, configuration and audit schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import (
    AccountRole,
    AccountStatus,
    DisputeOutcome,
    PriorityTier,
    RiskLevel,
    SafetyCategory,
    Severity,
)
from app.schemas.common import ORMModel


class DashboardMetrics(BaseModel):
    total_citizens: int
    total_volunteers: int
    approved_volunteers: int
    pending_verifications: int
    open_requests: int
    active_assignments: int
    completed_tasks: int
    sos_events_total: int
    sos_events_active: int
    safety_reports_open: int
    disputes_open: int
    pending_qualifications: int
    points_awarded_total: int
    generated_at: datetime


class AccountAdminRead(ORMModel):
    id: uuid.UUID
    role: AccountRole
    full_name: str
    phone: str | None = None
    email: str | None = None
    status: AccountStatus
    preferred_language: str
    suspended_reason: str | None = None
    suspended_at: datetime | None = None
    suspended_until: datetime | None = None
    institution_id: uuid.UUID | None = None
    created_at: datetime
    last_seen_at: datetime | None = None
    deletion_requested_at: datetime | None = None
    deletion_scheduled_for: datetime | None = None


class SuspendAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=500)
    suspend_for_hours: int | None = Field(default=None, ge=1, le=24 * 365)


class RestoreAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=500)


class PointsAdjustRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    points: int = Field(ge=-10000, le=10000)
    reason: str = Field(min_length=3, max_length=300)


class PointsReverseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=300)


class CategoryUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    priority_tier: PriorityTier | None = None
    risk_level: RiskLevel | None = None
    subcategories: list[str] | None = Field(default=None, max_length=20)
    required_skills: list[str] | None = Field(default=None, max_length=10)
    requires_qualifications: list[str] | None = Field(default=None, max_length=10)
    min_volunteer_age: int | None = Field(default=None, ge=16, le=99)
    allow_minor: bool | None = None
    points_difficulty: int | None = Field(default=None, ge=1, le=3)
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=999)

    @field_validator("subcategories", "required_skills", "requires_qualifications")
    @classmethod
    def _clean_list(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return list(dict.fromkeys(v.strip().lower().replace(" ", "_") for v in value if v.strip()))


class SettingUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: Any


class SettingRead(BaseModel):
    key: str
    value: Any
    default: Any
    type: str
    description: str
    is_override: bool = False


class AuditLogRead(ORMModel):
    id: uuid.UUID
    actor_id: uuid.UUID | None = None
    actor_role: str | None = None
    action: str
    entity_type: str | None = None
    entity_id: str | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    details: dict
    created_at: datetime


class AdminActionRead(ORMModel):
    id: uuid.UUID
    admin_id: uuid.UUID | None = None
    action: str
    entity_type: str
    entity_id: str | None = None
    reason: str
    details: dict
    created_at: datetime


class MatchingCandidateRead(BaseModel):
    volunteer_id: uuid.UUID
    display_name: str
    volunteer_code: str | None = None
    distance_km: float
    score: float
    breakdown: dict[str, float]
    active_tasks: int
    completed_tasks: int
    avg_rating: float | None = None
    rating_count: int = 0


class MatchingPreviewRead(BaseModel):
    request_id: uuid.UUID
    category_slug: str | None = None
    subcategory: str | None = None
    radius_km: float
    candidates: list[MatchingCandidateRead]
    total_candidates: int
