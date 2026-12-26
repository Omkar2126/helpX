"""AI classification schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import PriorityTier, Urgency
from app.schemas.common import ORMModel
from app.schemas.taxonomy import CategoryRead


class ClassifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=8, max_length=2000)


class ClassificationRead(ORMModel):
    id: uuid.UUID
    request_id: uuid.UUID | None = None
    input_text: str | None = None
    provider: str
    model: str
    fallback_used: bool
    suggested_category_slug: str | None = None
    category: CategoryRead | None = None
    subcategory: str | None = None
    priority_tier: PriorityTier | None = None
    urgency: Urgency | None = None
    required_skills: list[str] = Field(default_factory=list)
    risk_indicators: list[str] = Field(default_factory=list)
    professional_assistance_recommended: bool
    clarification_required: bool
    clarification_question: str | None = None
    explanation: str
    confidence: float
    created_at: datetime
