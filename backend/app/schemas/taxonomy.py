"""Taxonomy + skill read schemas."""

from __future__ import annotations

import uuid

from app.models.enums import PriorityTier, RiskLevel
from app.schemas.common import ORMModel


class CategoryRead(ORMModel):
    id: uuid.UUID
    slug: str
    name: str
    description: str
    icon: str | None = None
    priority_tier: PriorityTier
    risk_level: RiskLevel
    is_emergency: bool
    subcategories: list[str]
    required_skills: list[str]
    requires_qualifications: list[str]
    min_volunteer_age: int
    allow_minor: bool
    points_difficulty: int
    is_active: bool
    sort_order: int


class SkillRead(ORMModel):
    id: uuid.UUID
    code: str
    name: str
    description: str | None = None
    requires_qualification: bool
    qualification_type: str | None = None
    is_active: bool
