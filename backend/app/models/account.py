"""Accounts, citizen profiles, institutions and trusted contacts."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import JSONType, UTCDateTime, enum_type
from app.models.enums import AccountRole, AccountStatus


class Institution(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "institutions"

    name: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    # college | verification_center | ngo
    institution_type: Mapped[str] = mapped_column(String(32), nullable=False, default="college")
    city: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    state: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Account(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "accounts"

    role: Mapped[AccountRole] = mapped_column(enum_type(AccountRole), nullable=False, index=True)
    # Stable identity subject embedded in access tokens: account id for password
    # accounts, or the dev-token uid when AUTH_PROVIDER=local.
    auth_subject: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    # bcrypt hash for email/password accounts; NULL for local-dev identity accounts.
    password_hash: Mapped[str | None] = mapped_column(String(100), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True, unique=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(8), nullable=False, default="en")
    status: Mapped[AccountStatus] = mapped_column(
        enum_type(AccountStatus), nullable=False, default=AccountStatus.ACTIVE, index=True
    )
    # Affiliated institution for reviewers (and informational for students via profile).
    institution_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("institutions.id", ondelete="SET NULL"), nullable=True
    )

    suspended_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    suspended_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    suspended_until: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    # Any token whose auth_time predates this instant is rejected (logout / suspend / delete).
    tokens_valid_after: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    notification_preferences: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)

    last_seen_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    deletion_requested_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    deletion_scheduled_for: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    citizen_profile: Mapped["CitizenProfile | None"] = relationship(
        back_populates="account", uselist=False, cascade="all, delete-orphan"
    )
    volunteer_profile: Mapped["VolunteerProfile | None"] = relationship(  # noqa: F821
        back_populates="account", uselist=False, cascade="all, delete-orphan"
    )
    trusted_contacts: Mapped[list["TrustedContact"]] = relationship(  # noqa: F821
        back_populates="account", cascade="all, delete-orphan"
    )
    devices: Mapped[list["PushDevice"]] = relationship(  # noqa: F821
        back_populates="account", cascade="all, delete-orphan"
    )


class CitizenProfile(TimestampMixin, Base):
    __tablename__ = "citizen_profiles"

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    locality: Mapped[str | None] = mapped_column(String(160), nullable=True)
    city: Mapped[str | None] = mapped_column(String(80), nullable=True)
    state: Mapped[str | None] = mapped_column(String(80), nullable=True)

    account: Mapped[Account] = relationship(back_populates="citizen_profile")


class TrustedContact(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "trusted_contacts"
    __table_args__ = (UniqueConstraint("account_id", "phone", name="uq_trusted_contacts_account_phone"),)

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    relationship_label: Mapped[str | None] = mapped_column(String(60), nullable=True)
    notify_on_sos: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    account: Mapped[Account] = relationship(back_populates="trusted_contacts")
