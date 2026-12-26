"""Import every model so Base.metadata and Alembic autogenerate see the full schema."""

from app.db.base import Base
from app.models.account import Account, CitizenProfile, Institution, TrustedContact
from app.models.auth import RefreshToken
from app.models.notifications import (
    Notification,
    NotificationDelivery,
    OutboxMessage,
    PushDevice,
)
from app.models.requests import (
    AIClassification,
    Assignment,
    HelpRequest,
    RequestEvent,
    RequestLocation,
    RequestOffer,
    TaskFeedback,
    TaskProof,
)
from app.models.rewards import (
    AchievementBadge,
    PointTransaction,
    RewardItem,
    VolunteerAchievement,
    VolunteerCertificate,
)
from app.models.safety import AdminAction, AuditLog, Dispute, PlatformSetting, SafetyReport
from app.models.sos import SosAlertRecipient, SosEvent
from app.models.taxonomy import HelpCategory
from app.models.verification import IdentityVerification, VerificationDocument
from app.models.volunteer import (
    Skill,
    VolunteerAvailabilitySlot,
    VolunteerPreferredCategory,
    VolunteerProfile,
    VolunteerQualification,
    VolunteerSkill,
)

__all__ = [
    "Base",
    "Account",
    "CitizenProfile",
    "Institution",
    "TrustedContact",
    "RefreshToken",
    "Notification",
    "NotificationDelivery",
    "OutboxMessage",
    "PushDevice",
    "AIClassification",
    "Assignment",
    "HelpRequest",
    "RequestEvent",
    "RequestLocation",
    "RequestOffer",
    "TaskFeedback",
    "TaskProof",
    "AchievementBadge",
    "PointTransaction",
    "RewardItem",
    "VolunteerAchievement",
    "VolunteerCertificate",
    "AdminAction",
    "AuditLog",
    "Dispute",
    "PlatformSetting",
    "SafetyReport",
    "SosAlertRecipient",
    "SosEvent",
    "HelpCategory",
    "IdentityVerification",
    "VerificationDocument",
    "Skill",
    "VolunteerAvailabilitySlot",
    "VolunteerPreferredCategory",
    "VolunteerProfile",
    "VolunteerQualification",
    "VolunteerSkill",
]
