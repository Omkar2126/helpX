"""Points, badges, leaderboard, reward and certificate schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import CertificateStatus, PointTxnType
from app.schemas.common import ORMModel


class PointTransactionRead(ORMModel):
    id: uuid.UUID
    assignment_id: uuid.UUID | None = None
    txn_type: PointTxnType
    points: int
    reason: str
    reference: str
    created_at: datetime


class BadgeRead(ORMModel):
    id: uuid.UUID
    code: str
    name: str
    description: str
    icon: str | None = None
    criteria: dict


class EarnedBadgeRead(BaseModel):
    badge: BadgeRead
    awarded_at: datetime


class PointsSummaryRead(BaseModel):
    balance: int
    lifetime_earned: int
    completed_tasks: int
    active_tasks: int
    badges: list[EarnedBadgeRead] = Field(default_factory=list)
    certificates_count: int = 0
    recent_transactions: list[PointTransactionRead] = Field(default_factory=list)


class LeaderboardEntryRead(BaseModel):
    rank: int
    display_name: str
    points: int
    completed_tasks: int
    volunteer_code: str | None = None


class LeaderboardRead(BaseModel):
    entries: list[LeaderboardEntryRead]
    note: str = "Only opted-in, verified adult volunteers are shown."


class RewardItemRead(ORMModel):
    id: uuid.UUID
    code: str
    title: str
    description: str
    points_cost: int
    requires_min_tasks: int
    is_active: bool
    sort_order: int


class RedeemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reward_item_code: str = Field(min_length=3, max_length=60)


class CertificateRead(ORMModel):
    id: uuid.UUID
    certificate_no: str
    title: str
    points_spent: int
    status: CertificateStatus
    issued_at: datetime
    reward_item: RewardItemRead


class CertificateVerifyRead(BaseModel):
    certificate_no: str
    valid: bool
    title: str | None = None
    recipient_display_name: str | None = None
    issued_at: datetime | None = None
    status: CertificateStatus | None = None
    message: str
