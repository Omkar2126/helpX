"""Account registration, verification gating helpers, devices, preferences and deletion/purge."""

from __future__ import annotations

import logging
import re
import uuid
from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BadRequestError, ConflictError, ForbiddenError, NotFoundError, UnprocessableError
from app.core.security import TokenClaims, hash_password
from app.core.time import age_years, utcnow
from app.models.account import Account, CitizenProfile, Institution, TrustedContact
from app.models.auth import RefreshToken
from app.models.enums import (
    ACTIVE_ASSIGNMENT_STATUSES,
    AccountRole,
    AccountStatus,
    OfferStatus,
    RequestStatus,
    VerificationStatus,
)
from app.models.notifications import Notification, PushDevice
from app.models.requests import Assignment, HelpRequest, RequestOffer, TaskProof
from app.models.verification import IdentityVerification
from app.models.volunteer import VolunteerProfile
from app.schemas.auth import (
    NotificationPreferences,
    RegisterCitizenRequest,
    RegisterVolunteerRequest,
)
from app.services.audit import record_audit
from app.services.notifications import create_notification, merged_preferences
from app.services.storage import get_storage

logger = logging.getLogger(__name__)

_BLOCKED_REQUEST_STATUSES = (
    RequestStatus.OPEN,
    RequestStatus.OFFERS_RECEIVED,
    RequestStatus.VOLUNTEER_CONFIRMED,
    RequestStatus.IN_PROGRESS,
    RequestStatus.AWAITING_COMPLETION_CONFIRMATION,
    RequestStatus.DISPUTED,
)


# ── Registration ──────────────────────────────────────────────
def _generate_unique_volunteer_code(db: Session) -> str:
    for _ in range(10):
        code = f"HX-V-{uuid.uuid4().hex[:8].upper()}"
        exists = db.scalar(select(VolunteerProfile.account_id).where(VolunteerProfile.volunteer_code == code))
        if exists is None:
            return code
    return f"HX-V-{uuid.uuid4().hex[:12].upper()}"


_E164_RE = re.compile(r"^\+[1-9]\d{7,14}$")


def _create_account(
    db: Session,
    *,
    account_id: uuid.UUID,
    auth_subject: str,
    role: AccountRole,
    payload: RegisterCitizenRequest | RegisterVolunteerRequest,
    phone: str | None,
    email: str | None,
    password_hash: str | None,
) -> Account:
    """Validate role-specific payload, insert the Account + profile and record the audit event."""
    account = Account(
        id=account_id,
        role=role,
        auth_subject=auth_subject,
        password_hash=password_hash,
        phone=phone,
        email=email,
        full_name=payload.full_name,
        preferred_language=payload.preferred_language,
        status=AccountStatus.ACTIVE,
        notification_preferences={},
    )

    if isinstance(payload, RegisterCitizenRequest):
        account.citizen_profile = CitizenProfile(
            date_of_birth=payload.date_of_birth,
            locality=payload.locality,
            city=payload.city,
            state=payload.state,
        )
    else:
        if payload.institution_id is not None:
            institution = db.get(Institution, payload.institution_id)
            if institution is None or not institution.is_active:
                raise UnprocessableError("Selected institution does not exist.", code="INVALID_INSTITUTION")
        age = age_years(payload.date_of_birth) or 0
        if payload.volunteer_type.value == "adult" and age < 18:
            raise UnprocessableError("Adult volunteers must be 18 or older.", code="AGE_NOT_ELIGIBLE")
        if payload.volunteer_type.value == "student" and age < 16:
            raise UnprocessableError("Student volunteers must be 16 or older.", code="AGE_NOT_ELIGIBLE")
        if age < 18 and not (payload.guardian_consent and payload.guardian_contact and payload.institution_id):
            raise UnprocessableError(
                "Guardian consent, guardian contact and institution are required for volunteers under 18.",
                code="GUARDIAN_CONSENT_REQUIRED",
            )
        account.volunteer_profile = VolunteerProfile(
            volunteer_type=payload.volunteer_type,
            date_of_birth=payload.date_of_birth,
            institution_id=payload.institution_id,
            guardian_consent=payload.guardian_consent,
            guardian_contact=payload.guardian_contact,
            city=payload.city,
            languages=[str(lang)[:16] for lang in payload.languages][:8],
            is_available=False,
            service_radius_km=get_settings().DEFAULT_SERVICE_RADIUS_KM,
        )

    try:
        with db.begin_nested():
            db.add(account)
            db.flush()
    except IntegrityError as exc:
        # Lost a race on auth_subject / phone / email uniqueness.
        raise ConflictError("An account already exists for this identity.", code="ACCOUNT_EXISTS") from exc

    record_audit(
        db,
        "account.registered",
        actor=account,
        entity_type="account",
        entity_id=account.id,
        details={"role": role.value},
    )
    return account


def register_account(db: Session, principal: TokenClaims, payload: RegisterCitizenRequest | RegisterVolunteerRequest) -> Account:
    """Create (or idempotently return) an account bound to a verified local token identity.

    Used when ``AUTH_PROVIDER=local`` (development/tests). Role is fixed at
    registration: a citizen account can never be used on the volunteer app and
    vice-versa.
    """
    role = AccountRole.CITIZEN if isinstance(payload, RegisterCitizenRequest) else AccountRole.VOLUNTEER

    existing = db.scalar(select(Account).where(Account.auth_subject == principal.uid))
    if existing is not None:
        if existing.role != role:
            raise ForbiddenError(
                "This account is registered for a different HelpX application.", code="ROLE_MISMATCH"
            )
        return existing

    phone = (principal.phone or "").strip() or None
    if phone is None:
        raise UnprocessableError(
            "A verified phone number is required to register.", code="PHONE_REQUIRED"
        )
    email = (principal.email or "").strip().lower() or None

    if db.scalar(select(Account.id).where(Account.phone == phone)) is not None:
        raise ConflictError("An account already exists with this phone number.", code="PHONE_IN_USE")
    if email and db.scalar(select(Account.id).where(Account.email == email)) is not None:
        raise ConflictError("An account already exists with this email address.", code="EMAIL_IN_USE")

    account_id = uuid.uuid4()
    return _create_account(
        db,
        account_id=account_id,
        auth_subject=principal.uid,
        role=role,
        payload=payload,
        phone=phone,
        email=email,
        password_hash=None,
    )


def register_password_account(
    db: Session, payload: RegisterCitizenRequest | RegisterVolunteerRequest, *, email: str, password: str
) -> Account:
    """Create an email/password account with a backend-managed credential.

    ``auth_subject`` is the account's own UUID, which is what access tokens carry
    as ``sub``. The password is stored only as a bcrypt hash.
    """
    role = AccountRole.CITIZEN if isinstance(payload, RegisterCitizenRequest) else AccountRole.VOLUNTEER
    clean_email = email.strip().lower()
    phone = (payload.phone or "").strip() or None
    if phone is not None and not _E164_RE.fullmatch(phone):
        raise UnprocessableError(
            "phone must be an E.164 number such as +919876543210.", code="INVALID_PHONE"
        )
    if db.scalar(select(Account.id).where(Account.email == clean_email)) is not None:
        raise ConflictError("An account already exists with this email address.", code="EMAIL_IN_USE")
    if phone and db.scalar(select(Account.id).where(Account.phone == phone)) is not None:
        raise ConflictError("An account already exists with this phone number.", code="PHONE_IN_USE")
    try:
        password_hash = hash_password(password)
    except ValueError as exc:
        raise UnprocessableError(str(exc), code="INVALID_PASSWORD") from exc

    account_id = uuid.uuid4()
    return _create_account(
        db,
        account_id=account_id,
        auth_subject=str(account_id),
        role=role,
        payload=payload,
        phone=phone,
        email=clean_email,
        password_hash=password_hash,
    )


# ── Verification gating ─────────────────────────────────────────
def get_approved_verification(db: Session, account: Account) -> IdentityVerification | None:
    now = utcnow()
    return db.scalar(
        select(IdentityVerification)
        .where(
            IdentityVerification.account_id == account.id,
            IdentityVerification.status == VerificationStatus.APPROVED,
            IdentityVerification.expires_at.is_(None) | (IdentityVerification.expires_at > now),
        )
        .order_by(IdentityVerification.reviewed_at.desc(), IdentityVerification.created_at.desc())
    )


def get_latest_verification(db: Session, account_id: uuid.UUID) -> IdentityVerification | None:
    return db.scalar(
        select(IdentityVerification)
        .where(IdentityVerification.account_id == account_id)
        .order_by(IdentityVerification.created_at.desc())
    )


def is_verified(db: Session, account: Account) -> bool:
    return get_approved_verification(db, account) is not None


def require_verified_citizen(db: Session, account: Account) -> IdentityVerification:
    if account.role != AccountRole.CITIZEN:
        raise ForbiddenError("This action is only available to citizen accounts.", code="ROLE_FORBIDDEN")
    verification = get_approved_verification(db, account)
    if verification is None:
        raise ForbiddenError(
            "Identity verification must be approved before creating assistance requests.",
            code="VERIFICATION_REQUIRED",
        )
    return verification


def require_verified_volunteer(db: Session, account: Account) -> IdentityVerification:
    if account.role != AccountRole.VOLUNTEER:
        raise ForbiddenError("This action is only available to volunteer accounts.", code="ROLE_FORBIDDEN")
    verification = get_approved_verification(db, account)
    if verification is None:
        raise ForbiddenError(
            "Volunteer verification must be approved to access requests and tasks.",
            code="VERIFICATION_REQUIRED",
        )
    return verification


def permissions_for(db: Session, account: Account) -> dict[str, bool]:
    verified = is_verified(db, account)
    can_sos_alert = False
    if account.role == AccountRole.VOLUNTEER and verified:
        profile = db.get(VolunteerProfile, account.id)
        if profile is not None and profile.sos_opt_in and not is_minor_profile(profile):
            can_sos_alert = True
    return {
        "is_verified": verified,
        "can_create_request": account.role == AccountRole.CITIZEN and verified,
        "can_offer_help": account.role == AccountRole.VOLUNTEER and verified,
        "can_receive_sos_alerts": can_sos_alert,
    }


def is_minor_profile(profile: VolunteerProfile, today=None) -> bool:
    age = age_years(profile.date_of_birth, today)
    return age is not None and age < 18


def volunteer_age(profile: VolunteerProfile, today=None) -> int | None:
    return age_years(profile.date_of_birth, today)


# ── Deletion request / cancel / purge ───────────────────────────
def request_account_deletion(db: Session, account: Account, reason: str | None = None) -> Account:
    if account.status == AccountStatus.PENDING_DELETION:
        return account
    if account.role not in (AccountRole.CITIZEN, AccountRole.VOLUNTEER):
        raise ForbiddenError("Only citizen and volunteer accounts can be deleted in-app.", code="ROLE_FORBIDDEN")

    now = utcnow()
    settings = get_settings()

    if account.role == AccountRole.CITIZEN:
        blocking = db.scalar(
            select(func.count())
            .select_from(HelpRequest)
            .where(HelpRequest.citizen_id == account.id, HelpRequest.status.in_(_BLOCKED_REQUEST_STATUSES))
        )
        if blocking:
            raise ConflictError(
                "Cancel or complete your active requests before deleting your account.",
                code="ACTIVE_REQUEST_EXISTS",
            )
        drafts = db.scalars(
            select(HelpRequest).where(
                HelpRequest.citizen_id == account.id, HelpRequest.status == RequestStatus.DRAFT
            )
        ).all()
        for draft in drafts:
            draft.status = RequestStatus.CANCELED
            draft.cancel_reason = "Account deletion requested"
            draft.canceled_at = now
            draft.canceled_by_id = account.id
    else:
        active = db.scalar(
            select(func.count())
            .select_from(Assignment)
            .where(
                Assignment.volunteer_id == account.id,
                Assignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES),
            )
        )
        if active:
            raise ConflictError(
                "Finish or cancel your active tasks before deleting your account.",
                code="ACTIVE_TASK_EXISTS",
            )
        profile = db.get(VolunteerProfile, account.id)
        if profile is not None:
            profile.is_available = False
            profile.sos_opt_in = False
            profile.leaderboard_opt_in = False
        pending_offers = db.scalars(
            select(RequestOffer).where(
                RequestOffer.volunteer_id == account.id, RequestOffer.status == OfferStatus.PENDING
            )
        ).all()
        for offer in pending_offers:
            offer.status = OfferStatus.WITHDRAWN
            offer.responded_at = now

    account.status = AccountStatus.PENDING_DELETION
    account.deletion_requested_at = now
    account.deletion_scheduled_for = now + timedelta(days=settings.ACCOUNT_DELETION_GRACE_DAYS)
    create_notification(
        db,
        account.id,
        "account.deletion_requested",
        "Account deletion scheduled",
        f"Your account is scheduled for deletion on {account.deletion_scheduled_for.date().isoformat()}. "
        "Sign in again before then to cancel the request.",
        data={"deletion_scheduled_for": account.deletion_scheduled_for.isoformat()},
    )
    record_audit(
        db,
        "account.deletion_requested",
        actor=account,
        entity_type="account",
        entity_id=account.id,
        details={"reason": (reason or "")[:300]},
    )
    return account


def cancel_account_deletion(db: Session, account: Account) -> Account:
    if account.status != AccountStatus.PENDING_DELETION:
        raise ConflictError("No account deletion request is pending.", code="NO_DELETION_REQUEST")
    account.status = AccountStatus.ACTIVE
    account.deletion_requested_at = None
    account.deletion_scheduled_for = None
    record_audit(db, "account.deletion_cancelled", actor=account, entity_type="account", entity_id=account.id)
    return account


def purge_due_accounts(db: Session, now=None) -> int:
    """Anonymise accounts whose deletion grace period has elapsed and erase private objects."""
    reference_time = now or utcnow()
    due = db.scalars(
        select(Account).where(
            Account.status == AccountStatus.PENDING_DELETION,
            Account.deletion_scheduled_for.is_not(None),
            Account.deletion_scheduled_for <= reference_time,
        )
    ).all()
    storage = get_storage()
    for account in due:
        verifications = db.scalars(
            select(IdentityVerification).where(IdentityVerification.account_id == account.id)
        ).all()
        for verification in verifications:
            for document in list(verification.documents):
                try:
                    storage.delete(document.storage_key)
                except Exception:  # pragma: no cover - storage outage must not block purge
                    logger.warning("failed to delete verification document %s", document.storage_key)
                verification.documents.remove(document)
        proofs = db.scalars(select(TaskProof).where(TaskProof.uploaded_by_id == account.id)).all()
        for proof in proofs:
            try:
                storage.delete(proof.storage_key)
            except Exception:  # pragma: no cover
                logger.warning("failed to delete task proof %s", proof.storage_key)
            db.delete(proof)

        db.execute(delete(PushDevice).where(PushDevice.account_id == account.id))
        db.execute(delete(Notification).where(Notification.account_id == account.id))
        db.execute(delete(TrustedContact).where(TrustedContact.account_id == account.id))
        db.execute(delete(RefreshToken).where(RefreshToken.account_id == account.id))

        account.full_name = "Deleted user"
        account.phone = None
        account.email = None
        account.password_hash = None
        account.auth_subject = f"deleted:{account.id}"
        account.status = AccountStatus.DELETED
        account.deleted_at = reference_time
        account.tokens_valid_after = reference_time
        account.notification_preferences = {}
        account.preferred_language = "en"
        account.suspended_reason = None
        account.suspended_at = None
        account.institution_id = None

        citizen = db.get(CitizenProfile, account.id)
        if citizen is not None:
            citizen.date_of_birth = None
            citizen.locality = None
            citizen.city = None
            citizen.state = None

        volunteer = db.get(VolunteerProfile, account.id)
        if volunteer is not None:
            volunteer.date_of_birth = None
            volunteer.guardian_contact = None
            volunteer.current_lat = None
            volunteer.current_lng = None
            volunteer.location_updated_at = None
            volunteer.is_available = False
            volunteer.sos_opt_in = False
            volunteer.leaderboard_opt_in = False
            volunteer.languages = []
            volunteer.city = None
            volunteer.institution_id = None

        record_audit(
            db,
            "account.purged",
            actor_role="system",
            entity_type="account",
            entity_id=account.id,
        )
    db.flush()
    return len(due)


# ── Notification preferences & devices ──────────────────────────
def update_notification_preferences(db: Session, account: Account, prefs: NotificationPreferences) -> dict:
    account.notification_preferences = merged_preferences(prefs.model_dump())
    db.flush()
    return account.notification_preferences


def register_device(
    db: Session,
    account: Account,
    *,
    platform,
    provider,
    token: str,
    device_id: str | None = None,
) -> PushDevice:
    token = token.strip()
    if len(token) < 8:
        raise UnprocessableError("Push token is too short.", code="INVALID_PUSH_TOKEN")
    now = utcnow()
    device = db.scalar(select(PushDevice).where(PushDevice.token == token))
    if device is None:
        device = PushDevice(
            account_id=account.id,
            platform=platform,
            provider=provider,
            token=token,
            device_id=device_id,
            is_active=True,
            failure_count=0,
            last_seen_at=now,
        )
        db.add(device)
    else:
        # Token rotation / re-login: ownership moves to the authenticated account.
        device.account_id = account.id
        device.platform = platform
        device.provider = provider
        device.device_id = device_id
        device.is_active = True
        device.failure_count = 0
        device.last_seen_at = now
    db.flush()
    record_audit(
        db, "device.registered", actor=account, entity_type="push_device", entity_id=device.id,
        details={"platform": platform.value if hasattr(platform, "value") else str(platform)},
    )
    return device


def deactivate_device(db: Session, account: Account, device_id: uuid.UUID) -> None:
    device = db.get(PushDevice, device_id)
    if device is None or device.account_id != account.id:
        raise NotFoundError("Device not found.", code="DEVICE_NOT_FOUND")
    device.is_active = False
    db.flush()


def remove_device_by_token(db: Session, account: Account, token: str) -> None:
    device = db.scalar(select(PushDevice).where(PushDevice.token == token, PushDevice.account_id == account.id))
    if device is None:
        raise NotFoundError("Device not found.", code="DEVICE_NOT_FOUND")
    device.is_active = False
    db.flush()
