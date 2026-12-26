"""Volunteer profile, availability, skill and location schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import PushPlatform, PushProvider, VolunteerType
from app.schemas.taxonomy import SkillRead


class VolunteerProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_available: bool | None = None
    service_radius_km: float | None = Field(default=None, ge=0.5, le=25)
    preferred_category_slugs: list[str] | None = Field(default=None, max_length=20)
    city: str | None = Field(default=None, max_length=80)
    languages: list[str] | None = Field(default=None, max_length=8)
    sos_opt_in: bool | None = None
    leaderboard_opt_in: bool | None = None


class SkillsUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skill_codes: list[str] = Field(min_length=1, max_length=20)


class LocationUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class LocationUpdateResponse(BaseModel):
    latitude: float
    longitude: float
    location_updated_at: datetime


class VolunteerProfileRead(BaseModel):
    account_id: uuid.UUID
    full_name: str
    volunteer_type: VolunteerType
    volunteer_code: str | None = None
    date_of_birth: date | None = None
    age: int | None = None
    is_minor: bool
    institution_id: uuid.UUID | None = None
    guardian_consent: bool
    verified: bool
    is_available: bool
    service_radius_km: float
    city: str | None = None
    languages: list[str] = Field(default_factory=list)
    completed_tasks_count: int
    sos_opt_in: bool
    sos_eligible: bool
    leaderboard_opt_in: bool
    preferred_category_slugs: list[str] = Field(default_factory=list)
    skills: list[SkillRead] = Field(default_factory=list)
    approved_qualifications: list[str] = Field(default_factory=list)
    pending_qualifications_count: int = 0
    has_location: bool = False
    location_updated_at: datetime | None = None
    avg_rating: float | None = None
    rating_count: int = 0
    points_balance: int = 0
    active_tasks_count: int = 0


class AvailabilitySlotInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    weekday: int = Field(ge=0, le=6, description="0 = Monday … 6 = Sunday")
    start_time: str = Field(pattern="^([01]\\d|2[0-3]):[0-5]\\d$")
    end_time: str = Field(pattern="^([01]\\d|2[0-3]):[0-5]\\d$")


class AvailabilitySlotsReplaceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slots: list[AvailabilitySlotInput] = Field(max_length=28)


class AvailabilitySlotRead(BaseModel):
    id: uuid.UUID
    weekday: int
    start_time: str
    end_time: str


class NearbyFeedQuery(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=50)


class DeviceTokenResponse(BaseModel):
    id: uuid.UUID
    platform: PushPlatform
    provider: PushProvider
    device_id: str | None = None
    is_active: bool
    message: str = "Device registered"
