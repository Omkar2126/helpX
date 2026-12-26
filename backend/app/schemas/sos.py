"""SOS schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import AlertRecipientStatus, SosCategory, SosStatus
from app.schemas.common import ApproxLocationRead, ExactLocationRead


class SosCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: SosCategory
    description: str | None = Field(default=None, max_length=500)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    address_text: str | None = Field(default=None, max_length=300)
    consent_given: bool

    @field_validator("consent_given")
    @classmethod
    def _consent_required(cls, value: bool) -> bool:
        if value is not True:
            raise ValueError("Explicit location consent is required to send an SOS alert.")
        return value


class SosRecipientAdminRead(BaseModel):
    recipient_id: uuid.UUID
    volunteer_id: uuid.UUID
    volunteer_name: str | None = None
    volunteer_code: str | None = None
    distance_m: float | None = None
    status: AlertRecipientStatus
    attempts: int = 0
    last_error: str | None = None
    sent_at: datetime | None = None
    acknowledged_at: datetime | None = None


class SosRead(BaseModel):
    id: uuid.UUID
    citizen_id: uuid.UUID
    category: SosCategory
    description: str | None = None
    status: SosStatus
    consent_given: bool
    approx_location: ApproxLocationRead
    location: ExactLocationRead | None = None
    address_text: str | None = None
    official_emergency_number: str
    official_call_recommended: bool = True
    authorities_notified: bool = False
    authorities_notified_at: datetime | None = None
    authorities_note: str | None = None
    escalation_due_at: datetime | None = None
    escalated_at: datetime | None = None
    acknowledged_by_id: uuid.UUID | None = None
    acknowledged_at: datetime | None = None
    resolved_at: datetime | None = None
    canceled_at: datetime | None = None
    expires_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    alerts_queued: int = 0
    recipients: list[SosRecipientAdminRead] | None = None


class SosVolunteerAlertRead(BaseModel):
    recipient_id: uuid.UUID
    sos_event_id: uuid.UUID
    category: SosCategory
    description: str | None = None
    status: AlertRecipientStatus
    distance_m: float | None = None
    approx_location: ApproxLocationRead
    exact_location: ExactLocationRead | None = None
    citizen_name: str | None = None
    citizen_age: int | None = None
    official_emergency_number: str
    official_call_recommended: bool = True
    created_at: datetime
    acknowledged_at: datetime | None = None
    sent_at: datetime | None = None


class SosAcknowledgeResponse(BaseModel):
    recipient_id: uuid.UUID
    status: AlertRecipientStatus
    acknowledged_at: datetime
    sos_event_id: uuid.UUID
    sos_status: SosStatus
    message: str


class SosAdminEscalateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: str = Field(min_length=3, max_length=300)
    authorities_notified: bool = False


class SosAdminResolveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    outcome_note: str = Field(min_length=3, max_length=500)
