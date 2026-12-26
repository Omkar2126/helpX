"""Immutable points ledger, achievement badges, reward catalog and certificates."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import JSONType, UTCDateTime, enum_type
from app.models.enums import CertificateStatus, PointTxnType


class PointTransaction(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Append-only ledger. Balance is always SUM(points); rows are never mutated or deleted."""

    __tablename__ = "point_transactions"
    __table_args__ = (
        Index("ix_point_transactions_volunteer_created", "volunteer_id", "created_at"),
        Index("ix_point_transactions_type", "txn_type"),
    )

    volunteer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assignment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("assignments.id", ondelete="SET NULL"), nullable=True, index=True
    )
    txn_type: Mapped[PointTxnType] = mapped_column(enum_type(PointTxnType), nullable=False)
    points: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    # Idempotency key: "award:<assignment_id>", "feedback_bonus:<assignment_id>", "adjust:<uuid>" …
    reference: Mapped[str] = mapped_column(String(140), nullable=False, unique=True)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True
    )


class AchievementBadge(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "achievement_badges"

    code: Mapped[str] = mapped_column(String(60), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(400), nullable=False, default="")
    icon: Mapped[str | None] = mapped_column(String(40), nullable=True)
    criteria: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class VolunteerAchievement(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "volunteer_achievements"
    __table_args__ = (UniqueConstraint("volunteer_id", "badge_id", name="uq_volunteer_achievements_pair"),)

    volunteer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    badge_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("achievement_badges.id", ondelete="CASCADE"), nullable=False, index=True
    )
    awarded_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utcnow)

    badge: Mapped[AchievementBadge] = relationship(lazy="joined")


class RewardItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Redeemable rewards — currently verifiable certificates."""

    __tablename__ = "reward_items"

    code: Mapped[str] = mapped_column(String(60), nullable=False, unique=True, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    points_cost: Mapped[int] = mapped_column(Integer, nullable=False)
    requires_min_tasks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class VolunteerCertificate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "volunteer_certificates"

    volunteer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reward_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reward_items.id", ondelete="RESTRICT"), nullable=False
    )
    certificate_no: Mapped[str] = mapped_column(String(40), nullable=False, unique=True, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    points_spent: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[CertificateStatus] = mapped_column(
        enum_type(CertificateStatus), nullable=False, default=CertificateStatus.ISSUED
    )
    issued_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utcnow)

    reward_item: Mapped[RewardItem] = relationship(lazy="joined")
    volunteer: Mapped["Account"] = relationship(lazy="joined")  # noqa: F821
