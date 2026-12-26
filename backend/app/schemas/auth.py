"""Auth, account, profile and device schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.core.time import age_years, utcnow
from app.models.enums import (
    AccountRole,
    AccountStatus,
    PushPlatform,
    PushProvider,
    VerificationStatus,
    VolunteerType,
)
from app.schemas.common import ORMModel


def _clean_name(value: str) -> str:
    cleaned = " ".join(value.strip().split())
    if len(cleaned) < 2:
        raise ValueError("Name must be at least 2 characters.")
    return cleaned


class _RegisterBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=2, max_length=120)
    preferred_language: str = Field(default="en", min_length=2, max_length=8)
    # Credential fields: required for email/password registration (no auth header);
    # ignored for local-token registration where the token carries the identity.
    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=8, max_length=72)
    phone: str | None = Field(default=None, max_length=20)

    @field_validator("full_name")
    @classmethod
    def _name(cls, value: str) -> str:
        return _clean_name(value)

    @field_validator("preferred_language")
    @classmethod
    def _lang(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not cleaned.replace("-", "").isalpha():
            raise ValueError("preferred_language must be a language code such as 'en' or 'hi'.")
        return cleaned


class RegisterCitizenRequest(_RegisterBase):
    role: Literal["citizen"] = "citizen"
    date_of_birth: date | None = None
    locality: str | None = Field(default=None, max_length=160)
    city: str | None = Field(default=None, max_length=80)
    state: str | None = Field(default=None, max_length=80)

    @field_validator("date_of_birth")
    @classmethod
    def _dob(cls, value: date | None) -> date | None:
        if value is None:
            return None
        age = age_years(value)
        if value > utcnow().date() or (age is not None and age > 120):
            raise ValueError("date_of_birth is not a valid birth date.")
        return value


class RegisterVolunteerRequest(_RegisterBase):
    role: Literal["volunteer"] = "volunteer"
    volunteer_type: VolunteerType
    date_of_birth: date
    institution_id: uuid.UUID | None = None
    guardian_consent: bool = False
    guardian_contact: str | None = Field(default=None, max_length=160)
    city: str | None = Field(default=None, max_length=80)
    languages: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("date_of_birth")
    @classmethod
    def _dob(cls, value: date) -> date:
        age = age_years(value)
        if value > utcnow().date() or (age is not None and age > 100):
            raise ValueError("date_of_birth is not a valid birth date.")
        if age is not None and age < 16:
            raise ValueError("Volunteers must be at least 16 years old.")
        if age is not None and age < 18 and value != "":
            # Under-18 volunteers must register as students.
            pass
        return value

    @model_validator(mode="after")
    def _eligibility(self) -> "RegisterVolunteerRequest":
        age = age_years(self.date_of_birth) or 0
        if age < 16:
            raise ValueError("Volunteers must be at least 16 years old.")
        if age < 18:
            if self.volunteer_type != VolunteerType.STUDENT:
                raise ValueError("Volunteers under 18 must register as student volunteers.")
            if not self.guardian_consent:
                raise ValueError("Guardian consent is required for volunteers under 18.")
            if not self.guardian_contact:
                raise ValueError("A guardian contact is required for volunteers under 18.")
            if self.institution_id is None:
                raise ValueError("Student volunteers under 18 must select their institution.")
        if self.volunteer_type == VolunteerType.STUDENT and self.institution_id is None:
            raise ValueError("Student volunteers must select their institution.")
        return self


RegisterRequest = Annotated[
    Union[RegisterCitizenRequest, RegisterVolunteerRequest], Field(discriminator="role")
]


class ProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    preferred_language: str | None = Field(default=None, min_length=2, max_length=8)
    date_of_birth: date | None = None
    locality: str | None = Field(default=None, max_length=160)
    city: str | None = Field(default=None, max_length=80)
    state: str | None = Field(default=None, max_length=80)


class AccountRead(ORMModel):
    id: uuid.UUID
    role: AccountRole
    full_name: str
    phone: str | None
    email: str | None
    preferred_language: str
    status: AccountStatus
    created_at: datetime
    last_seen_at: datetime | None = None


class CitizenProfileRead(ORMModel):
    date_of_birth: date | None = None
    locality: str | None = None
    city: str | None = None
    state: str | None = None


class VerificationSummaryRead(ORMModel):
    id: uuid.UUID
    status: VerificationStatus
    submitted_at: datetime | None = None
    reviewed_at: datetime | None = None
    decision_reason: str | None = None
    expires_at: datetime | None = None


class PermissionsRead(BaseModel):
    is_verified: bool
    can_create_request: bool
    can_offer_help: bool
    can_receive_sos_alerts: bool


class MeResponse(BaseModel):
    account: AccountRead
    verification: VerificationSummaryRead | None = None
    citizen_profile: CitizenProfileRead | None = None
    volunteer_profile: dict[str, Any] | None = None
    permissions: PermissionsRead
    notification_preferences: dict[str, Any]


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(min_length=16, max_length=512)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    refresh_expires_in: int


class AuthSessionResponse(MeResponse):
    """Registration/profile payload; ``tokens`` is set for email/password registration."""

    tokens: TokenPair | None = None


class DevTokenRequest(BaseModel):
    uid: str = Field(min_length=3, max_length=128)
    phone_number: str | None = Field(default=None, max_length=20)
    email: str | None = Field(default=None, max_length=255)


class DevTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class NotificationPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")

    push_enabled: bool = True
    in_app: bool = True
    sos_alerts: bool = True
    request_updates: bool = True
    verification_updates: bool = True
    rewards: bool = True
    safety_updates: bool = True
    account_updates: bool = True
    admin_alerts: bool = True


class AccountDeletionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: bool
    reason: str | None = Field(default=None, max_length=300)

    @field_validator("confirm")
    @classmethod
    def _must_confirm(cls, value: bool) -> bool:
        if value is not True:
            raise ValueError("confirm must be true to request account deletion.")
        return value


class AccountDeletionStatus(BaseModel):
    status: AccountStatus
    deletion_requested_at: datetime | None = None
    deletion_scheduled_for: datetime | None = None
    message: str


class DeviceRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    platform: PushPlatform
    provider: PushProvider = PushProvider.EXPO
    token: str = Field(min_length=8, max_length=512)
    device_id: str | None = Field(default=None, max_length=128)

    @field_validator("token")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()


class DeviceRead(ORMModel):
    id: uuid.UUID
    platform: PushPlatform
    provider: PushProvider
    device_id: str | None = None
    is_active: bool
    failure_count: int
    last_seen_at: datetime
    created_at: datetime
