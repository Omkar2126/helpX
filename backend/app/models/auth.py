"""Rotating refresh-token sessions (hashed at rest)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin
from app.db.types import UTCDateTime


class RefreshToken(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """One refresh token. Rotation revokes the old row and links it to its successor.

    Only the SHA-256 hash of the opaque token is stored. Every rotation keeps the
    same ``family_id``; presenting an already-rotated token is treated as reuse
    (possible theft) and revokes the whole family plus every session of the
    account (``Account.tokens_valid_after``).
    """

    __tablename__ = "refresh_tokens"
    __table_args__ = (
        Index("ix_refresh_tokens_account_family", "account_id", "family_id"),
        Index("ix_refresh_tokens_account_revoked", "account_id", "revoked_at"),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    family_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    # rotated | logout | suspended | reuse | expired
    revoked_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    replaced_by_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
