"""Domain enumerations (stored as validated VARCHARs — portable across MySQL and SQLite)."""

from __future__ import annotations

from enum import StrEnum


class AccountRole(StrEnum):
    CITIZEN = "citizen"
    VOLUNTEER = "volunteer"
    ADMIN = "admin"
    INSTITUTION_REVIEWER = "institution_reviewer"


class AccountStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    PENDING_DELETION = "pending_deletion"
    DELETED = "deleted"


class VolunteerType(StrEnum):
    STUDENT = "student"
    ADULT = "adult"


class VerificationStatus(StrEnum):
    DRAFT = "draft"
    PENDING = "pending"
    RESUBMISSION_REQUESTED = "resubmission_requested"
    APPROVED = "approved"
    REJECTED = "rejected"
    REVOKED = "revoked"
    EXPIRED = "expired"


class ScanStatus(StrEnum):
    PENDING = "pending"
    CLEAN = "clean"
    INFECTED = "infected"
    FAILED = "failed"
    UNSCANNED = "unscanned"


class PriorityTier(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


PRIORITY_ORDER: dict[PriorityTier, int] = {
    PriorityTier.LOW: 0,
    PriorityTier.MEDIUM: 1,
    PriorityTier.HIGH: 2,
}


class Urgency(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class RequestStatus(StrEnum):
    DRAFT = "draft"
    OPEN = "open"
    OFFERS_RECEIVED = "offers_received"
    VOLUNTEER_CONFIRMED = "volunteer_confirmed"
    IN_PROGRESS = "in_progress"
    AWAITING_COMPLETION_CONFIRMATION = "awaiting_completion_confirmation"
    COMPLETED = "completed"
    CANCELED = "canceled"
    EXPIRED = "expired"
    DISPUTED = "disputed"


ACTIVE_REQUEST_STATUSES: frozenset[RequestStatus] = frozenset(
    {RequestStatus.OPEN, RequestStatus.OFFERS_RECEIVED}
)


class WhenNeeded(StrEnum):
    IMMEDIATE = "immediate"
    SCHEDULED = "scheduled"


class OfferStatus(StrEnum):
    PENDING = "pending"
    SELECTED = "selected"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"
    EXPIRED = "expired"


class AssignmentStatus(StrEnum):
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    COMPLETED = "completed"
    CANCELED = "canceled"
    DISPUTED = "disputed"


ACTIVE_ASSIGNMENT_STATUSES: frozenset[AssignmentStatus] = frozenset(
    {
        AssignmentStatus.ASSIGNED,
        AssignmentStatus.IN_PROGRESS,
        AssignmentStatus.AWAITING_CONFIRMATION,
        AssignmentStatus.DISPUTED,
    }
)

ACTIVE_ASSIGNMENT_VALUES_SQL = "('assigned','in_progress','awaiting_confirmation','disputed')"


class QualificationStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    REVOKED = "revoked"


class PointTxnType(StrEnum):
    AWARD = "award"
    FEEDBACK_BONUS = "feedback_bonus"
    ADJUSTMENT = "adjustment"
    REDEMPTION = "redemption"
    REVERSAL = "reversal"


class CertificateStatus(StrEnum):
    ISSUED = "issued"
    REVOKED = "revoked"


class PushPlatform(StrEnum):
    ANDROID = "android"
    IOS = "ios"


class PushProvider(StrEnum):
    EXPO = "expo"


class DeliveryStatus(StrEnum):
    QUEUED = "queued"
    SENT = "sent"
    FAILED = "failed"
    INVALID_TOKEN = "invalid_token"


class OutboxStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    DONE = "done"
    FAILED = "failed"


class SosCategory(StrEnum):
    MEDICAL = "medical"
    PERSONAL_SAFETY = "personal_safety"
    FIRE = "fire"
    ACCIDENT = "accident"
    OTHER = "other"


class SosStatus(StrEnum):
    ALERTING = "alerting"
    ACKNOWLEDGED = "acknowledged"
    ESCALATED = "escalated"
    RESOLVED = "resolved"
    CANCELED = "canceled"
    EXPIRED = "expired"


SOS_ACTIVE_STATUSES: frozenset[SosStatus] = frozenset(
    {SosStatus.ALERTING, SosStatus.ACKNOWLEDGED, SosStatus.ESCALATED}
)


class AlertRecipientStatus(StrEnum):
    QUEUED = "queued"
    SENT = "sent"
    FAILED = "failed"
    INVALID_TOKEN = "invalid_token"
    ACKNOWLEDGED = "acknowledged"
    EXPIRED = "expired"


class SafetyCategory(StrEnum):
    HARASSMENT = "harassment"
    SAFETY_CONCERN = "safety_concern"
    FRAUD = "fraud"
    INAPPROPRIATE_BEHAVIOUR = "inappropriate_behaviour"
    PRIVACY = "privacy"
    OTHER = "other"


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ReportStatus(StrEnum):
    OPEN = "open"
    UNDER_REVIEW = "under_review"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class DisputeStatus(StrEnum):
    OPEN = "open"
    UNDER_REVIEW = "under_review"
    RESOLVED = "resolved"


class DisputeOutcome(StrEnum):
    COMPLETE_TASK = "complete_task"
    CANCEL_TASK = "cancel_task"
    REOPEN = "reopen"
