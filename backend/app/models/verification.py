"""Identity verification applications and private document metadata."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import UTCDateTime, enum_type
from app.models.enums import AccountRole, ScanStatus, VerificationStatus, VolunteerType


class IdentityVerification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "identity_verifications"
    __table_args__ = (
        Index("ix_identity_verifications_account_status", "account_id", "status"),
        Index("ix_identity_verifications_status_created", "status", "created_at"),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[AccountRole] = mapped_column(enum_type(AccountRole), nullable=False)
    volunteer_type: Mapped[VolunteerType | None] = mapped_column(
        enum_type(VolunteerType), nullable=True
    )
    document_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    institution_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("institutions.id", ondelete="SET NULL"), nullable=True
    )
    guardian_consent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    guardian_contact: Mapped[str | None] = mapped_column(String(160), nullable=True)

    status: Mapped[VerificationStatus] = mapped_column(
        enum_type(VerificationStatus), nullable=False, default=VerificationStatus.DRAFT
    )
    submitted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL"), nullable=True
    )
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    documents: Mapped[list["VerificationDocument"]] = relationship(
        back_populates="verification",
        cascade="all, delete-orphan",
        order_by="VerificationDocument.created_at",
    )


class VerificationDocument(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "verification_documents"

    verification_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("identity_verifications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_type: Mapped[str] = mapped_column(String(40), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False, unique=True)
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    scan_status: Mapped[ScanStatus] = mapped_column(
        enum_type(ScanStatus), nullable=False, default=ScanStatus.PENDING
    )
    scan_details: Mapped[str | None] = mapped_column(String(255), nullable=True)
    uploaded_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    verification: Mapped[IdentityVerification] = relationship(back_populates="documents")
