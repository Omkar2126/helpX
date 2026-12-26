"""Emergency SOS events and per-recipient alert tracking."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import UTCDateTime, enum_type
from app.models.enums import AlertRecipientStatus, SosCategory, SosStatus


class SosEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "sos_events"
    __table_args__ = (
        Index("ix_sos_events_citizen_created", "citizen_id", "created_at"),
        Index("ix_sos_events_status_escalation", "status", "escalation_due_at"),
        Index("ix_sos_events_coords", "latitude", "longitude"),
    )

    citizen_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category: Mapped[SosCategory] = mapped_column(enum_type(SosCategory), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    public_latitude: Mapped[float] = mapped_column(Float, nullable=False)
    public_longitude: Mapped[float] = mapped_column(Float, nullable=False)
    address_text: Mapped[str | None] = mapped_column(String(300), nullable=True)
    consent_given: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    status: Mapped[SosStatus] = mapped_column(
        enum_type(SosStatus), nullable=False, default=SosStatus.ALERTING, index=True
    )
    official_emergency_number: Mapped[str] = mapped_column(String(20), nullable=False, default="112")
    # Only ever set by an administrator recording an offline authority contact.
    authorities_notified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    authorities_notified_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    authorities_note: Mapped[str | None] = mapped_column(String(300), nullable=True)

    escalation_due_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    escalated_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    acknowledged_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    canceled_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    citizen: Mapped["Account"] = relationship(foreign_keys=[citizen_id], lazy="joined")  # noqa: F821
    recipients: Mapped[list["SosAlertRecipient"]] = relationship(
        back_populates="sos_event", cascade="all, delete-orphan"
    )


class SosAlertRecipient(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "sos_alert_recipients"
    __table_args__ = (
        UniqueConstraint("sos_event_id", "volunteer_id", name="uq_sos_recipients_event_volunteer"),
        Index("ix_sos_recipients_volunteer_status", "volunteer_id", "status"),
    )

    sos_event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sos_events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    volunteer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    distance_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[AlertRecipientStatus] = mapped_column(
        enum_type(AlertRecipientStatus), nullable=False, default=AlertRecipientStatus.QUEUED
    )
    notification_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("notifications.id", ondelete="SET NULL"), nullable=True
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    sos_event: Mapped[SosEvent] = relationship(back_populates="recipients")
    volunteer: Mapped["Account"] = relationship(lazy="joined")  # noqa: F821
