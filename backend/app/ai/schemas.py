"""Strict schema for AI classification output — validated before it ever reaches the DB."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import PriorityTier, Urgency


class AIClassificationOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    category_slug: str = Field(min_length=1, max_length=60)
    subcategory: str | None = Field(default=None, max_length=60)
    priority_tier: PriorityTier
    urgency: Urgency
    required_skills: list[str] = Field(default_factory=list, max_length=8)
    risk_indicators: list[str] = Field(default_factory=list, max_length=8)
    professional_assistance_recommended: bool = False
    clarification_required: bool = False
    clarification_question: str | None = Field(default=None, max_length=300)
    explanation: str = Field(default="", max_length=800)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)

    @field_validator("required_skills", "risk_indicators", mode="before")
    @classmethod
    def _coerce_list(cls, value):
        if value is None:
            return []
        if isinstance(value, str):
            return [value]
        if isinstance(value, list):
            return [str(v)[:80] for v in value][:8]
        return []

    @field_validator("category_slug", mode="before")
    @classmethod
    def _normalise_slug(cls, value):
        return str(value).strip().lower().replace(" ", "_").replace("-", "_") if value else ""

    @field_validator("subcategory", mode="before")
    @classmethod
    def _normalise_sub(cls, value):
        if value is None:
            return None
        text = str(value).strip().lower().replace(" ", "_").replace("-", "_")
        return text or None

    @field_validator("priority_tier", mode="before")
    @classmethod
    def _normalise_priority(cls, value):
        text = str(value).strip().lower()
        aliases = {"urgent": "high", "emergency": "high", "basic": "low", "skill": "medium", "moderate": "medium"}
        return aliases.get(text, text)

    @field_validator("urgency", mode="before")
    @classmethod
    def _normalise_urgency(cls, value):
        text = str(value).strip().lower()
        aliases = {"medium": "normal", "moderate": "normal", "urgent": "high", "emergency": "critical"}
        return aliases.get(text, text)

    @field_validator("clarification_question", mode="before")
    @classmethod
    def _clean_question(cls, value):
        if value is None:
            return None
        text = str(value).strip()
        return text[:300] or None
