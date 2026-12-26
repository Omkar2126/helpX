"""Verification, document, qualification and institution schemas."""

from __future__ import annotations

import uuid
from datetime import datetime, time

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import (
    AccountRole,
    QualificationStatus,
    ScanStatus,
    VerificationStatus,
    VolunteerType,
)
from app.schemas.common import ORMModel


class InstitutionRead(ORMModel):
    id: uuid.UUID
    name: str
    institution_type: str
    city: str
    state: str
    is_active: bool


class InstitutionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=3, max_length=160)
    institution_type: str = Field(pattern="^(college|verification_center|ngo)$")
    city: str = Field(min_length=2, max_length=80)
    state: str = Field(min_length=2, max_length=80)
    contact_email: str | None = Field(default=None, max_length=255)


class InstitutionUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=3, max_length=160)
    institution_type: str | None = Field(default=None, pattern="^(college|verification_center|ngo)$")
    city: str | None = Field(default=None, min_length=2, max_length=80)
    state: str | None = Field(default=None, min_length=2, max_length=80)
    contact_email: str | None = Field(default=None, max_length=255)
    is_active: bool | None = None


class VerificationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_type: str | None = Field(default=None, max_length=40)
    guardian_consent: bool | None = None
    guardian_contact: str | None = Field(default=None, max_length=160)

    @field_validator("document_type")
    @classmethod
    def _doc_type(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower().replace(" ", "_").replace("-", "_")
        if not cleaned.replace("_", "").isalnum() or len(cleaned) > 40:
            raise ValueError("document_type must be snake_case (e.g. aadhaar, student_id).")
        return cleaned


class DocumentUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_type: str = Field(min_length=2, max_length=40)
    filename: str | None = Field(default=None, max_length=255)
    content_type: str = Field(min_length=3, max_length=100)
    size_bytes: int = Field(gt=0, le=25 * 1024 * 1024)

    @field_validator("document_type")
    @classmethod
    def _doc_type(cls, value: str) -> str:
        return value.strip().lower().replace(" ", "_").replace("-", "_")


class DocumentUploadTicketResponse(BaseModel):
    document_id: uuid.UUID
    upload_url: str
    method: str = "PUT"
    headers: dict[str, str]
    expires_in: int


class DocumentRead(ORMModel):
    id: uuid.UUID
    document_type: str
    original_filename: str | None = None
    content_type: str
    size_bytes: int
    scan_status: ScanStatus
    scan_details: str | None = None
    uploaded_at: datetime | None = None
    created_at: datetime


class VerificationRead(ORMModel):
    id: uuid.UUID
    account_id: uuid.UUID
    role: AccountRole
    volunteer_type: VolunteerType | None = None
    document_type: str | None = None
    institution_id: uuid.UUID | None = None
    guardian_consent: bool
    guardian_contact: str | None = None
    status: VerificationStatus
    submitted_at: datetime | None = None
    reviewed_at: datetime | None = None
    reviewed_by_id: uuid.UUID | None = None
    decision_reason: str | None = None
    expires_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    documents: list[DocumentRead] = Field(default_factory=list)


class AdminVerificationRead(VerificationRead):
    applicant_name: str | None = None
    applicant_phone: str | None = None
    applicant_email: str | None = None
    institution_name: str | None = None
    applicant_age: int | None = None
    applicant_is_minor: bool | None = None


class VerificationDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: str = Field(pattern="^(approve|reject|request_resubmission)$")
    reason: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _reason_required(self) -> "VerificationDecisionRequest":
        if self.decision in ("reject", "request_resubmission") and (not self.reason or len(self.reason.strip()) < 3):
            raise ValueError("A reason is required when rejecting or requesting resubmission.")
        return self


class VerificationRevokeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=500)


class DownloadUrlResponse(BaseModel):
    url: str
    expires_in: int


class QualificationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    qualification_type: str = Field(min_length=3, max_length=48)
    title: str = Field(min_length=2, max_length=160)
    issuing_body: str | None = Field(default=None, max_length=160)
    expires_at: datetime | None = None

    @field_validator("qualification_type")
    @classmethod
    def _qtype(cls, value: str) -> str:
        return value.strip().lower().replace(" ", "_").replace("-", "_")


class QualificationRead(ORMModel):
    id: uuid.UUID
    volunteer_id: uuid.UUID
    qualification_type: str
    title: str
    issuing_body: str | None = None
    status: QualificationStatus
    expires_at: datetime | None = None
    reviewed_at: datetime | None = None
    reviewed_by_id: uuid.UUID | None = None
    review_note: str | None = None
    created_at: datetime


class QualificationDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: str = Field(pattern="^(approve|reject)$")
    note: str | None = Field(default=None, max_length=500)


class AvailabilitySlotInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    weekday: int = Field(ge=0, le=6, description="0 = Monday … 6 = Sunday")
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def _order(self) -> "AvailabilitySlotInput":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time.")
        return self


class AvailabilitySlotRead(ORMModel):
    id: uuid.UUID
    weekday: int
    start_time: time
    end_time: time
