"""Help requests, locations, AI classifications, offers, assignments, proofs and feedback."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import JSONType, UTCDateTime, enum_type
from app.models.enums import (
    AssignmentStatus,
    OfferStatus,
    PriorityTier,
    RequestStatus,
    ScanStatus,
    Urgency,
    WhenNeeded,
)

_ACTIVE_ASSIGNMENT_SQL = (
    "CASE WHEN status IN ('assigned','in_progress','awaiting_confirmation','disputed') "
    "THEN request_id ELSE NULL END"
)

class HelpRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "help_requests"
    __table_args__ = (
        Index("ix_help_requests_citizen_status", "citizen_id", "status"),
        Index("ix_help_requests_status_category", "status", "category_id"),
        Index("ix_help_requests_status_expires", "status", "expires_at"),
    )

    citizen_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("help_categories.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    subcategory: Mapped[str | None] = mapped_column(String(60), nullable=True)
    priority_tier: Mapped[PriorityTier] = mapped_column(
        enum_type(PriorityTier), nullable=False, default=PriorityTier.LOW
    )
    urgency: Mapped[Urgency] = mapped_column(
        enum_type(Urgency), nullable=False, default=Urgency.NORMAL
    )
    status: Mapped[RequestStatus] = mapped_column(
        enum_type(RequestStatus), nullable=False, default=RequestStatus.DRAFT, index=True
    )
    when_needed: Mapped[WhenNeeded] = mapped_column(
        enum_type(WhenNeeded), nullable=False, default=WhenNeeded.IMMEDIATE
    )
    scheduled_for: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    additional_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    public_area_label: Mapped[str | None] = mapped_column(String(160), nullable=True)

    cancel_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    canceled_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True
    )
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    canceled_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    # Optimistic concurrency guard (SQLAlchemy bumps this on every UPDATE).
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    __mapper_args__ = {"version_id_col": version}

    category: Mapped["HelpCategory | None"] = relationship(lazy="joined")  # noqa: F821
    location: Mapped["RequestLocation | None"] = relationship(
        back_populates="request", uselist=False, cascade="all, delete-orphan", lazy="joined"
    )
    citizen: Mapped["Account"] = relationship(  # noqa: F821
        foreign_keys=[citizen_id], lazy="joined"
    )
    offers: Mapped[list["RequestOffer"]] = relationship(
        back_populates="request", cascade="all, delete-orphan"
    )
    assignments: Mapped[list["Assignment"]] = relationship(
        back_populates="request", cascade="all, delete-orphan", order_by="Assignment.created_at"
    )
    events: Mapped[list["RequestEvent"]] = relationship(
        back_populates="request", cascade="all, delete-orphan", order_by="RequestEvent.created_at"
    )
    classifications: Mapped[list["AIClassification"]] = relationship(
        back_populates="request", order_by="AIClassification.created_at"
    )


class RequestLocation(CreatedAtMixin, Base):
    __tablename__ = "request_locations"
    __table_args__ = (
        CheckConstraint("latitude >= -90 AND latitude <= 90", name="latitude_range"),
        CheckConstraint("longitude >= -180 AND longitude <= 180", name="longitude_range"),
        # Normal B-tree index used by the bounding-box pre-filter (MySQL & SQLite).
        Index("ix_request_locations_coords", "latitude", "longitude"),
    )

    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("help_requests.id", ondelete="CASCADE"), primary_key=True
    )
    # Precise coordinates are protected: never returned before assignment.
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    # Coarse coordinates safe for discovery feeds.
    public_latitude: Mapped[float] = mapped_column(Float, nullable=False)
    public_longitude: Mapped[float] = mapped_column(Float, nullable=False)

    address_line: Mapped[str | None] = mapped_column(String(300), nullable=True)
    landmark: Mapped[str | None] = mapped_column(String(160), nullable=True)
    area_label: Mapped[str | None] = mapped_column(String(160), nullable=True)
    city: Mapped[str | None] = mapped_column(String(80), nullable=True)
    state: Mapped[str | None] = mapped_column(String(80), nullable=True)

    request: Mapped[HelpRequest] = relationship(back_populates="location")


class AIClassification(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "ai_classifications"
    __table_args__ = (Index("ix_ai_classifications_account_created", "account_id", "created_at"),)

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    request_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("help_requests.id", ondelete="SET NULL"), nullable=True, index=True
    )
    input_text: Mapped[str] = mapped_column(Text, nullable=False)

    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    model: Mapped[str] = mapped_column(String(80), nullable=False)

    category_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("help_categories.id", ondelete="SET NULL"), nullable=True
    )
    suggested_category_slug: Mapped[str | None] = mapped_column(String(60), nullable=True)
    subcategory: Mapped[str | None] = mapped_column(String(60), nullable=True)
    priority_tier: Mapped[PriorityTier | None] = mapped_column(enum_type(PriorityTier), nullable=True)
    urgency: Mapped[Urgency | None] = mapped_column(enum_type(Urgency), nullable=True)
    required_skills: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    risk_indicators: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    professional_assistance_recommended: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    clarification_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    clarification_question: Mapped[str | None] = mapped_column(String(300), nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    fallback_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    raw_output: Mapped[dict | None] = mapped_column(JSONType, nullable=True)

    category: Mapped["HelpCategory | None"] = relationship(lazy="joined")  # noqa: F821
    request: Mapped[HelpRequest | None] = relationship(back_populates="classifications")


class RequestOffer(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "request_offers"
    __table_args__ = (
        UniqueConstraint("request_id", "volunteer_id", name="uq_request_offers_request_volunteer"),
        Index("ix_request_offers_volunteer_status", "volunteer_id", "status"),
    )

    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("help_requests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    volunteer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[OfferStatus] = mapped_column(
        enum_type(OfferStatus), nullable=False, default=OfferStatus.PENDING, index=True
    )
    responded_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    request: Mapped[HelpRequest] = relationship(back_populates="offers")
    volunteer: Mapped["Account"] = relationship(lazy="joined")  # noqa: F821


class Assignment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "assignments"
    __table_args__ = (
        # Defense-in-depth: one ACTIVE assignment per request even under concurrency.
        # MySQL has no partial indexes, so a VIRTUAL generated column mirrors
        # ``request_id`` while the assignment is active and is NULL otherwise;
        # a plain UNIQUE index allows many NULLs (historical assignments) but at
        # most one active row per request. This is portable with SQLite too.
        # VIRTUAL (not STORED) keeps the FK ``request_id ON DELETE CASCADE``:
        # MySQL forbids CASCADE/SET NULL on a base column of a STORED generated
        # column, while a virtual column indexed uniquely behaves identically.
        Index("uq_assignments_active_request", "active_request_id", unique=True),
        Index("ix_assignments_volunteer_status", "volunteer_id", "status"),
    )

    # NULL unless status is active; the unique index above enforces one active assignment.
    active_request_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        Computed(_ACTIVE_ASSIGNMENT_SQL, persisted=False),
        nullable=True,
    )

    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("help_requests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    volunteer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    offer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("request_offers.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[AssignmentStatus] = mapped_column(
        enum_type(AssignmentStatus), nullable=False, default=AssignmentStatus.ASSIGNED, index=True
    )
    assigned_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    canceled_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    canceled_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True
    )
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)

    request: Mapped[HelpRequest] = relationship(back_populates="assignments")
    volunteer: Mapped["Account"] = relationship(foreign_keys=[volunteer_id], lazy="joined")  # noqa: F821
    proofs: Mapped[list["TaskProof"]] = relationship(
        back_populates="assignment", cascade="all, delete-orphan", order_by="TaskProof.created_at"
    )
    feedback: Mapped["TaskFeedback | None"] = relationship(
        back_populates="assignment", uselist=False, cascade="all, delete-orphan"
    )


class TaskProof(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Photo evidence uploaded by the volunteer on task completion."""

    __tablename__ = "task_proofs"

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assignments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False, unique=True)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    caption: Mapped[str | None] = mapped_column(String(200), nullable=True)
    scan_status: Mapped[ScanStatus] = mapped_column(
        enum_type(ScanStatus), nullable=False, default=ScanStatus.PENDING
    )

    assignment: Mapped[Assignment] = relationship(back_populates="proofs")


class RequestEvent(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "request_events"
    __table_args__ = (Index("ix_request_events_request_created", "request_id", "created_at"),)

    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("help_requests.id", ondelete="CASCADE"), nullable=False
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)

    request: Mapped[HelpRequest] = relationship(back_populates="events")


class TaskFeedback(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "task_feedback"
    __table_args__ = (
        CheckConstraint("rating >= 1 AND rating <= 5", name="rating_range"),
        UniqueConstraint("assignment_id", name="uq_task_feedback_assignment"),
    )

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assignments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("help_requests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    citizen_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    safety_issue_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    assignment: Mapped[Assignment] = relationship(back_populates="feedback")
