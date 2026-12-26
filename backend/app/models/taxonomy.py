"""Assistance category taxonomy (with priority tier, required skills & qualifications)."""

from __future__ import annotations

from sqlalchemy import Boolean, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import JSONType, enum_type
from app.models.enums import PriorityTier, RiskLevel


class HelpCategory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "help_categories"

    slug: Mapped[str] = mapped_column(String(60), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    icon: Mapped[str | None] = mapped_column(String(40), nullable=True)
    priority_tier: Mapped[PriorityTier] = mapped_column(
        enum_type(PriorityTier), nullable=False, default=PriorityTier.LOW, index=True
    )
    risk_level: Mapped[RiskLevel] = mapped_column(
        enum_type(RiskLevel), nullable=False, default=RiskLevel.LOW
    )
    is_emergency: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    subcategories: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    required_skills: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    requires_qualifications: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    min_volunteer_age: Mapped[int] = mapped_column(Integer, nullable=False, default=18)
    allow_minor: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    points_difficulty: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
