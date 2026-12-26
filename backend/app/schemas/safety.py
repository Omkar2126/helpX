"""Safety report and trusted-contact schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import ReportStatus, SafetyCategory, Severity
from app.schemas.common import ORMModel


class SafetyReportCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reported_account_id: uuid.UUID | None = None
    request_id: uuid.UUID | None = None
    assignment_id: uuid.UUID | None = None
    category: SafetyCategory
    description: str = Field(min_length=10, max_length=2000)
    severity: Severity = Severity.MEDIUM

    @field_validator("description")
    @classmethod
    def _strip(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 10:
            raise ValueError("Please describe the issue in at least 10 characters.")
        return cleaned


class SafetyReportResolveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str = Field(pattern="^(resolved|dismissed)$")
    resolution_note: str = Field(min_length=3, max_length=2000)
    suspend_reported_account: bool = False
    suspend_reason: str | None = Field(default=None, max_length=500)


class SafetyReportRead(ORMModel):
    id: uuid.UUID
    reporter_id: uuid.UUID
    reported_account_id: uuid.UUID | None = None
    request_id: uuid.UUID | None = None
    assignment_id: uuid.UUID | None = None
    category: SafetyCategory
    description: str
    severity: Severity
    status: ReportStatus
    resolution_note: str | None = None
    resolved_by_id: uuid.UUID | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class TrustedContactCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=6, max_length=20)
    relationship_label: str | None = Field(default=None, max_length=60)
    notify_on_sos: bool = True

    @field_validator("phone")
    @classmethod
    def _phone(cls, value: str) -> str:
        cleaned = value.strip().replace(" ", "").replace("-", "")
        if not cleaned.startswith("+") or not cleaned[1:].isdigit() or not (8 <= len(cleaned) <= 16):
            raise ValueError("phone must be in E.164 format, e.g. +919876543210.")
        return cleaned


class TrustedContactUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=120)
    relationship_label: str | None = Field(default=None, max_length=60)
    notify_on_sos: bool | None = None


class TrustedContactRead(ORMModel):
    id: uuid.UUID
    name: str
    phone: str
    relationship_label: str | None = None
    notify_on_sos: bool
    created_at: datetime
