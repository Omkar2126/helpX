"""Volunteer profiles, skills, qualifications and availability."""

from __future__ import annotations

import uuid
from datetime import date, datetime, time

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import JSONType, UTCDateTime, enum_type
from app.models.enums import QualificationStatus, VolunteerType


class Skill(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "skills"

    code: Mapped[str] = mapped_column(String(60), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(400), nullable=True)
    requires_qualification: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Qualification type that unlocks this skill (e.g. "electrical_safety").
    qualification_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class VolunteerProfile(TimestampMixin, Base):
    __tablename__ = "volunteer_profiles"
    __table_args__ = (
        # Normal B-tree index used by the bounding-box pre-filter (MySQL & SQLite).
        Index("ix_volunteer_profiles_location", "current_lat", "current_lng"),
        CheckConstraint(
            "service_radius_km >= 0.5 AND service_radius_km <= 25",
            name="service_radius_range",
        ),
        CheckConstraint(
            "current_lat IS NULL OR (current_lat >= -90 AND current_lat <= 90)",
            name="current_lat_range",
        ),
        CheckConstraint(
            "current_lng IS NULL OR (current_lng >= -180 AND current_lng <= 180)",
            name="current_lng_range",
        ),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    volunteer_type: Mapped[VolunteerType] = mapped_column(enum_type(VolunteerType), nullable=False)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    institution_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("institutions.id", ondelete="SET NULL"), nullable=True
    )
    guardian_consent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    guardian_contact: Mapped[str | None] = mapped_column(String(160), nullable=True)
    volunteer_code: Mapped[str | None] = mapped_column(String(32), nullable=True, unique=True)

    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    service_radius_km: Mapped[float] = mapped_column(Float, nullable=False, default=5.0)
    current_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    current_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_updated_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    city: Mapped[str | None] = mapped_column(String(80), nullable=True)
    languages: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)

    completed_tasks_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sos_opt_in: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    leaderboard_opt_in: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    account: Mapped["Account"] = relationship(back_populates="volunteer_profile")  # noqa: F821
    skills: Mapped[list["VolunteerSkill"]] = relationship(
        back_populates="volunteer", cascade="all, delete-orphan"
    )
    qualifications: Mapped[list["VolunteerQualification"]] = relationship(
        back_populates="volunteer", cascade="all, delete-orphan"
    )
    availability_slots: Mapped[list["VolunteerAvailabilitySlot"]] = relationship(
        back_populates="volunteer", cascade="all, delete-orphan"
    )
    preferred_categories: Mapped[list["VolunteerPreferredCategory"]] = relationship(
        back_populates="volunteer", cascade="all, delete-orphan"
    )


class VolunteerSkill(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "volunteer_skills"
    __table_args__ = (UniqueConstraint("volunteer_id", "skill_id", name="uq_volunteer_skills_pair"),)

    volunteer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("volunteer_profiles.account_id", ondelete="CASCADE"), nullable=False, index=True
    )
    skill_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("skills.id", ondelete="CASCADE"), nullable=False, index=True
    )
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utcnow)

    volunteer: Mapped[VolunteerProfile] = relationship(back_populates="skills")
    skill: Mapped[Skill] = relationship()


class VolunteerQualification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "volunteer_qualifications"
    __table_args__ = (
        Index("ix_volunteer_qualifications_lookup", "volunteer_id", "qualification_type", "status"),
    )

    volunteer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("volunteer_profiles.account_id", ondelete="CASCADE"), nullable=False, index=True
    )
    qualification_type: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    issuing_body: Mapped[str | None] = mapped_column(String(160), nullable=True)
    status: Mapped[QualificationStatus] = mapped_column(
        enum_type(QualificationStatus), nullable=False, default=QualificationStatus.PENDING
    )
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    review_note: Mapped[str | None] = mapped_column(String(500), nullable=True)

    volunteer: Mapped[VolunteerProfile] = relationship(back_populates="qualifications")


class VolunteerAvailabilitySlot(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "volunteer_availability_slots"
    __table_args__ = (
        CheckConstraint("weekday >= 0 AND weekday <= 6", name="weekday_range"),
        CheckConstraint("end_time > start_time", name="time_range"),
    )

    volunteer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("volunteer_profiles.account_id", ondelete="CASCADE"), nullable=False, index=True
    )
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)  # 0 = Monday … 6 = Sunday
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utcnow)

    volunteer: Mapped[VolunteerProfile] = relationship(back_populates="availability_slots")


class VolunteerPreferredCategory(Base):
    __tablename__ = "volunteer_preferred_categories"

    volunteer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("volunteer_profiles.account_id", ondelete="CASCADE"), primary_key=True
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("help_categories.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utcnow)

    volunteer: Mapped[VolunteerProfile] = relationship(back_populates="preferred_categories")
