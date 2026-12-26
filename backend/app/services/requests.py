"""Help-request lifecycle: drafts, submission, broadcast, offers, selection, confirmation, feedback."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnprocessableError,
)
from app.core.time import utcnow
from app.models.account import Account, CitizenProfile
from app.models.enums import (
    ACTIVE_ASSIGNMENT_STATUSES,
    PRIORITY_ORDER,
    AccountRole,
    AccountStatus,
    AssignmentStatus,
    DisputeStatus,
    OfferStatus,
    PriorityTier,
    RequestStatus,
    SafetyCategory,
    Severity,
    Urgency,
    VerificationStatus,
    WhenNeeded,
)
from app.models.requests import (
    AIClassification,
    Assignment,
    HelpRequest,
    RequestEvent,
    RequestLocation,
    RequestOffer,
    TaskFeedback,
)
from app.models.safety import Dispute, SafetyReport
from app.models.taxonomy import HelpCategory
from app.models.verification import IdentityVerification
from app.models.volunteer import VolunteerProfile
from app.schemas.request import (
    FeedbackCreateRequest,
    RequestCreateRequest,
    RequestUpdateRequest,
)
from app.services.accounts import (
    require_verified_citizen,
    volunteer_age,
)
from app.services.audit import record_audit
from app.services.completion import finalize_assignment_completion
from app.services.events import add_request_event
from app.services.geo import haversine_km, round_public
from app.services.matching import (
    active_task_count,
    effective_qualifications,
    effective_skills,
    evaluate_request_for_volunteer,
    find_ranked_volunteers,
    check_volunteer_eligibility,
)
from app.services.notifications import create_notification, enqueue_outbox, notify_admins
from app.services.points import award_feedback_bonus
from app.services.settings import get_setting

logger = logging.getLogger(__name__)

_URGENCY_ORDER: dict[Urgency, int] = {
    Urgency.LOW: 0, Urgency.NORMAL: 1, Urgency.HIGH: 2, Urgency.CRITICAL: 3,
}
_EDITABLE_STATUSES = (RequestStatus.DRAFT, RequestStatus.OPEN, RequestStatus.OFFERS_RECEIVED)
_ACTIVE_REQUEST_STATUSES = (
    RequestStatus.OPEN,
    RequestStatus.OFFERS_RECEIVED,
    RequestStatus.VOLUNTEER_CONFIRMED,
    RequestStatus.IN_PROGRESS,
    RequestStatus.AWAITING_COMPLETION_CONFIRMATION,
    RequestStatus.DISPUTED,
)


def _max_priority(a: PriorityTier, b: PriorityTier) -> PriorityTier:
    return a if PRIORITY_ORDER[a] >= PRIORITY_ORDER[b] else b


def _max_urgency(a: Urgency, b: Urgency) -> Urgency:
    return a if _URGENCY_ORDER[a] >= _URGENCY_ORDER[b] else b


# ── Lookup helpers ──────────────────────────────────────────────
def get_active_category_by_slug(db: Session, slug: str) -> HelpCategory:
    category = db.scalar(select(HelpCategory).where(HelpCategory.slug == slug))
    if category is None or not category.is_active:
        raise UnprocessableError(
            f"Unknown or inactive category '{slug}'.", code="INVALID_CATEGORY"
        )
    return category


def validate_subcategory(category: HelpCategory, subcategory: str | None) -> str | None:
    if subcategory is None:
        return None
    if subcategory not in (category.subcategories or []):
        raise UnprocessableError(
            "Subcategory does not belong to the selected category.",
            code="INVALID_SUBCATEGORY",
            details={"allowed": list(category.subcategories or [])},
        )
    return subcategory


def emergency_guidance(db: Session) -> str:
    number = get_setting(db, "default_official_emergency_number")
    return (
        f"This may be a medical emergency. Call {number} (official emergency services) "
        "immediately. HelpX volunteers are community members and are not a substitute "
        "for emergency services."
    )


def lock_request_row(db: Session, request_id: uuid.UUID) -> HelpRequest:
    """Lock the request row (no eager joins) then return the ORM instance."""
    db.execute(select(HelpRequest.id).where(HelpRequest.id == request_id).with_for_update())
    request = db.get(HelpRequest, request_id)
    if request is None:
        raise NotFoundError("Request not found.", code="REQUEST_NOT_FOUND")
    return request


def get_request_or_404(db: Session, request_id: uuid.UUID) -> HelpRequest:
    request = db.get(HelpRequest, request_id)
    if request is None:
        raise NotFoundError("Request not found.", code="REQUEST_NOT_FOUND")
    return request


def active_assignment_for(db: Session, request_id: uuid.UUID) -> Assignment | None:
    return db.scalar(
        select(Assignment)
        .where(
            Assignment.request_id == request_id,
            Assignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES),
        )
        .order_by(Assignment.assigned_at.desc())
    )


def latest_assignment_for(db: Session, request_id: uuid.UUID) -> Assignment | None:
    return db.scalar(
        select(Assignment)
        .where(Assignment.request_id == request_id)
        .order_by(Assignment.assigned_at.desc())
    )


def _status_from_offers(db: Session, request: HelpRequest) -> RequestStatus:
    pending = db.scalar(
        select(func.count(RequestOffer.id)).where(
            RequestOffer.request_id == request.id, RequestOffer.status == OfferStatus.PENDING
        )
    )
    return RequestStatus.OFFERS_RECEIVED if pending else RequestStatus.OPEN


def _apply_priority(
    db: Session,
    request: HelpRequest,
    category: HelpCategory,
    category_changed: bool,
    classification: AIClassification | None = None,
) -> None:
    priority = category.priority_tier
    if category.is_emergency:
        priority = PriorityTier.HIGH
    if classification is not None and classification.priority_tier is not None:
        priority = _max_priority(priority, classification.priority_tier)
        if classification.category_id == category.id and classification.priority_tier == PriorityTier.HIGH:
            priority = PriorityTier.HIGH
    if category_changed or request.priority_tier is None:
        request.priority_tier = priority
    else:
        # Never silently downgrade a previously escalated request.
        request.priority_tier = _max_priority(request.priority_tier, priority)


def _notify_broadcast(
    db: Session, request: HelpRequest, category: HelpCategory, *, exclude: set[uuid.UUID] | None = None
) -> int:
    limit = int(get_setting(db, "request_broadcast_limit"))
    ranked = find_ranked_volunteers(db, request, limit=max(limit, 1))
    exclude = exclude or set()
    sent = 0
    area = request.public_area_label or "nearby"
    if category.is_emergency:
        title = "Medical emergency nearby"
        body = (
            f"Someone needs urgent help near {area}. Only open this if you are qualified and "
            "can respond. Always make sure 112 has been called."
        )
    else:
        title = f"New request nearby: {category.name}"
        body = f"{request.title[:80]} — {area}. Open HelpX to view details and offer help."
    for item in ranked:
        if item.account_id in exclude:
            continue
        created = create_notification(
            db,
            item.account_id,
            "request.new_match",
            title,
            body,
            data={
                "request_id": str(request.id),
                "category_slug": category.slug,
                "priority_tier": request.priority_tier.value,
            },
        )
        if created is not None:
            sent += 1
        if sent >= limit:
            break
    return sent


# ── Create / update / submit ────────────────────────────────────
def _build_location(payload_location) -> RequestLocation:
    public_lat, public_lng = round_public(payload_location.latitude, payload_location.longitude)
    return RequestLocation(
        latitude=payload_location.latitude,
        longitude=payload_location.longitude,
        public_latitude=public_lat,
        public_longitude=public_lng,
        address_line=payload_location.address_line,
        landmark=payload_location.landmark,
        area_label=payload_location.area_label,
        city=payload_location.city,
        state=payload_location.state,
    )


def _link_classification(
    db: Session, account: Account, request: HelpRequest, classification_id: uuid.UUID | None
) -> AIClassification | None:
    if classification_id is None:
        return None
    classification = db.get(AIClassification, classification_id)
    if classification is None or classification.account_id != account.id:
        raise UnprocessableError("AI classification not found.", code="INVALID_CLASSIFICATION")
    if classification.request_id is not None and classification.request_id != request.id:
        raise ConflictError("This classification is already linked to another request.", code="CLASSIFICATION_IN_USE")
    classification.request_id = request.id
    return classification


def create_request(db: Session, account: Account, payload: RequestCreateRequest) -> HelpRequest:
    require_verified_citizen(db, account)
    category = get_active_category_by_slug(db, payload.category_slug)
    subcategory = validate_subcategory(category, payload.subcategory)
    if category.is_emergency and not payload.submit:
        # Drafts are allowed, but the client is always reminded of the emergency guidance.
        pass

    now = utcnow()
    request = HelpRequest(
        citizen_id=account.id,
        category_id=category.id,
        title=payload.title,
        description=payload.description,
        subcategory=subcategory,
        priority_tier=category.priority_tier,
        urgency=payload.urgency or Urgency.NORMAL,
        status=RequestStatus.DRAFT,
        when_needed=payload.when_needed,
        scheduled_for=payload.scheduled_for if payload.when_needed == WhenNeeded.SCHEDULED else None,
        additional_instructions=payload.additional_instructions,
        public_area_label=(payload.location.area_label or payload.location.city or None),
    )
    request.location = _build_location(payload.location)
    if request.scheduled_for is not None and request.scheduled_for <= now:
        raise UnprocessableError("scheduled_for must be in the future.", code="INVALID_SCHEDULE")
    # Flush first so the server-generated UUID exists before linking classification rows.
    db.add(request)
    db.flush()
    classification = _link_classification(db, account, request, payload.ai_classification_id)
    _apply_priority(db, request, category, True, classification)
    if category.is_emergency:
        request.urgency = _max_urgency(request.urgency, Urgency.HIGH)
    elif classification is not None and classification.urgency is not None:
        request.urgency = _max_urgency(request.urgency, classification.urgency)
    db.flush()
    add_request_event(
        db,
        request,
        "request.created",
        actor_id=account.id,
        payload={"category": category.slug, "status": request.status.value},
    )
    record_audit(
        db,
        "request.created",
        actor=account,
        entity_type="help_request",
        entity_id=request.id,
        details={"category": category.slug, "priority_tier": request.priority_tier.value},
    )
    if payload.submit:
        _submit(db, account, request, category)
    return request


def _submit(db: Session, account: Account, request: HelpRequest, category: HelpCategory) -> None:
    if request.status != RequestStatus.DRAFT:
        raise ConflictError("Only draft requests can be submitted.", code="INVALID_STATUS")
    if category is None or not category.is_active:
        raise UnprocessableError("The selected category is no longer available.", code="INVALID_CATEGORY")
    validate_subcategory(category, request.subcategory)
    if request.location is None:
        raise UnprocessableError("A location is required to submit a request.", code="LOCATION_REQUIRED")
    if request.when_needed == WhenNeeded.SCHEDULED:
        if request.scheduled_for is None or request.scheduled_for <= utcnow():
            raise UnprocessableError("scheduled_for must be in the future.", code="INVALID_SCHEDULE")

    now = utcnow()
    expiry_hours = int(get_setting(db, "request_expiry_hours"))
    request.status = RequestStatus.OPEN
    request.submitted_at = now
    request.expires_at = now + timedelta(hours=expiry_hours)
    db.flush()

    add_request_event(
        db,
        request,
        "request.submitted",
        actor_id=account.id,
        payload={"priority_tier": request.priority_tier.value, "expires_at": request.expires_at.isoformat()},
    )
    notified = _notify_broadcast(db, request, category)
    add_request_event(db, request, "request.broadcast", actor_id=account.id, payload={"volunteers_notified": notified})

    if category.is_emergency:
        notify_admins(
            db,
            "admin.emergency_request",
            "Emergency request submitted",
            f"{account.full_name} submitted a medical emergency request: \"{request.title[:80]}\".",
            data={"request_id": str(request.id), "priority_tier": request.priority_tier.value},
        )
        create_notification(
            db,
            account.id,
            "request.emergency_advisory",
            "Call emergency services now",
            emergency_guidance(db),
            data={"request_id": str(request.id), "official_emergency_number": get_setting(db, "default_official_emergency_number")},
        )
    enqueue_outbox(
        db,
        "realtime.event",
        {
            "account_ids": [str(account.id)],
            "event": "request.submitted",
            "data": {"request_id": str(request.id)},
        },
    )


def submit_request(db: Session, account: Account, request_id: uuid.UUID) -> HelpRequest:
    require_verified_citizen(db, account)
    request = lock_request_row(db, request_id)
    if request.citizen_id != account.id:
        raise NotFoundError("Request not found.", code="REQUEST_NOT_FOUND")
    category = request.category or (db.get(HelpCategory, request.category_id) if request.category_id else None)
    if category is None:
        raise UnprocessableError("Choose a category before submitting.", code="CATEGORY_REQUIRED")
    _submit(db, account, request, category)
    return request


def update_request(
    db: Session, account: Account, request_id: uuid.UUID, payload: RequestUpdateRequest
) -> HelpRequest:
    request = lock_request_row(db, request_id)
    if request.citizen_id != account.id:
        raise NotFoundError("Request not found.", code="REQUEST_NOT_FOUND")
    if request.status not in _EDITABLE_STATUSES:
        raise ConflictError(
            "This request can no longer be edited because a volunteer has been confirmed or it is closed.",
            code="REQUEST_NOT_EDITABLE",
        )

    now = utcnow()
    fields = payload.model_fields_set
    old_category_id = request.category_id

    if "category_slug" in fields and payload.category_slug:
        category = get_active_category_by_slug(db, payload.category_slug)
        request.category_id = category.id
        request.category = category
        if "subcategory" not in fields:
            # Reset an incompatible subcategory from the previous category.
            if request.subcategory not in (category.subcategories or []):
                request.subcategory = None
    else:
        category = request.category or (db.get(HelpCategory, request.category_id) if request.category_id else None)
        if category is None:
            raise UnprocessableError("Request has no category.", code="CATEGORY_REQUIRED")

    if "subcategory" in fields:
        request.subcategory = validate_subcategory(category, payload.subcategory)
    elif request.subcategory is not None and request.subcategory not in (category.subcategories or []):
        raise UnprocessableError("Subcategory does not belong to the selected category.", code="INVALID_SUBCATEGORY")

    if "title" in fields and payload.title is not None:
        request.title = payload.title.strip()
    if "description" in fields and payload.description is not None:
        request.description = payload.description.strip()
    if "additional_instructions" in fields:
        request.additional_instructions = (payload.additional_instructions or "").strip() or None
    if "urgency" in fields and payload.urgency is not None:
        request.urgency = payload.urgency
    if "when_needed" in fields and payload.when_needed is not None:
        request.when_needed = payload.when_needed
        if payload.when_needed == WhenNeeded.IMMEDIATE:
            request.scheduled_for = None
    if "scheduled_for" in fields:
        request.scheduled_for = payload.scheduled_for
    if request.when_needed == WhenNeeded.SCHEDULED:
        if request.scheduled_for is None or request.scheduled_for <= now:
            raise UnprocessableError("scheduled_for must be in the future.", code="INVALID_SCHEDULE")
    else:
        request.scheduled_for = None
    if "location" in fields and payload.location is not None:
        loc = payload.location
        new_location = _build_location(loc)
        if request.location is None:
            request.location = new_location
        else:
            request.location.latitude = new_location.latitude
            request.location.longitude = new_location.longitude
            request.location.public_latitude = new_location.public_latitude
            request.location.public_longitude = new_location.public_longitude
            request.location.address_line = new_location.address_line
            request.location.landmark = new_location.landmark
            request.location.area_label = new_location.area_label
            request.location.city = new_location.city
            request.location.state = new_location.state
        request.public_area_label = loc.area_label or loc.city or None

    if "urgency" in fields and payload.urgency is not None:
        request.urgency = payload.urgency
    linked = db.scalar(
        select(AIClassification).where(AIClassification.request_id == request.id).order_by(AIClassification.created_at.desc())
    )
    _apply_priority(db, request, category, category.id != old_category_id, linked)
    if category.is_emergency:
        request.urgency = _max_urgency(request.urgency, Urgency.HIGH)
    if request.priority_tier == PriorityTier.HIGH:
        request.urgency = _max_urgency(request.urgency, Urgency.HIGH)

    try:
        db.flush()
    except Exception as exc:  # stale version → optimistic lock conflict
        from sqlalchemy.orm.exc import StaleDataError

        if isinstance(exc, StaleDataError):
            raise ConflictError(
                "The request was modified by another action. Refresh and try again.", code="CONCURRENT_UPDATE"
            ) from exc
        raise
    add_request_event(db, request, "request.updated", actor_id=account.id, payload={"fields": sorted(fields)})
    record_audit(
        db, "request.updated", actor=account, entity_type="help_request", entity_id=request.id,
        details={"fields": sorted(fields)},
    )
    return request


def cancel_request(db: Session, account: Account, request_id: uuid.UUID, reason: str | None) -> HelpRequest:
    request = lock_request_row(db, request_id)
    if request.citizen_id != account.id:
        raise NotFoundError("Request not found.", code="REQUEST_NOT_FOUND")
    if request.status in (RequestStatus.CANCELED, RequestStatus.COMPLETED, RequestStatus.EXPIRED):
        raise ConflictError("This request is already closed.", code="REQUEST_CLOSED")
    active = active_assignment_for(db, request.id)
    if active is not None:
        raise ConflictError(
            "A volunteer is already assigned. Ask them to cancel or open a dispute instead.",
            code="ACTIVE_ASSIGNMENT_EXISTS",
            details={"assignment_id": str(active.id)},
        )
    now = utcnow()
    reason_clean = (reason or "").strip()[:300] or None
    request.status = RequestStatus.CANCELED
    request.canceled_at = now
    request.canceled_by_id = account.id
    request.cancel_reason = reason_clean or "Canceled by citizen"
    offers = db.scalars(
        select(RequestOffer).where(RequestOffer.request_id == request.id, RequestOffer.status == OfferStatus.PENDING)
    ).all()
    for offer in offers:
        offer.status = OfferStatus.REJECTED
        offer.responded_at = now
        create_notification(
            db, offer.volunteer_id, "offer.request_canceled", "Request canceled",
            f"The request \"{request.title[:80]}\" you offered to help with was canceled.",
            data={"request_id": str(request.id)},
        )
    db.flush()
    add_request_event(db, request, "request.canceled", actor_id=account.id, payload={"reason": reason_clean})
    record_audit(db, "request.canceled", actor=account, entity_type="help_request", entity_id=request.id)
    return request


# ── Reads ───────────────────────────────────────────────────────
def list_my_requests(
    db: Session,
    account: Account,
    *,
    status: RequestStatus | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[HelpRequest], int]:
    conditions = [HelpRequest.citizen_id == account.id]
    if status is not None:
        conditions.append(HelpRequest.status == status)
    base = select(HelpRequest).where(*conditions)
    total = int(db.scalar(select(func.count()).select_from(base.subquery())) or 0)
    items = db.scalars(
        base.order_by(HelpRequest.created_at.desc(), HelpRequest.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).unique().all()
    return list(items), total


def get_my_request(db: Session, account: Account, request_id: uuid.UUID) -> HelpRequest:
    request = get_request_or_404(db, request_id)
    if request.citizen_id != account.id:
        # Do not confirm existence of other citizens' requests.
        raise NotFoundError("Request not found.", code="REQUEST_NOT_FOUND")
    return request


def request_events(db: Session, account: Account, request_id: uuid.UUID) -> list[RequestEvent]:
    request = get_request_or_404(db, request_id)
    allowed = request.citizen_id == account.id or account.role == AccountRole.ADMIN
    if not allowed and account.role == AccountRole.VOLUNTEER:
        # Volunteers who have offered on, or worked on, the request may follow its timeline.
        has_offer = db.scalar(
            select(RequestOffer.id)
            .where(RequestOffer.request_id == request.id, RequestOffer.volunteer_id == account.id)
            .limit(1)
        )
        has_assignment = db.scalar(
            select(Assignment.id)
            .where(Assignment.request_id == request.id, Assignment.volunteer_id == account.id)
            .limit(1)
        )
        allowed = has_offer is not None or has_assignment is not None
    if not allowed:
        raise NotFoundError("Request not found.", code="REQUEST_NOT_FOUND")
    return list(
        db.scalars(
            select(RequestEvent)
            .where(RequestEvent.request_id == request.id)
            .order_by(RequestEvent.created_at.asc(), RequestEvent.id.asc())
        ).all()
    )


def rebroadcast_request(
    db: Session,
    request: HelpRequest,
    *,
    exclude_volunteer_ids: set[uuid.UUID] | None = None,
) -> int:
    """Notify freshly matched volunteers (after a volunteer cancels or a dispute reopens)."""
    category = request.category or (db.get(HelpCategory, request.category_id) if request.category_id else None)
    if category is None or request.status not in (RequestStatus.OPEN, RequestStatus.OFFERS_RECEIVED):
        return 0
    notified = _notify_broadcast(db, request, category, exclude=exclude_volunteer_ids or set())
    add_request_event(
        db, request, "request.broadcast", payload={"volunteers_notified": notified, "rebroadcast": True}
    )
    return notified


# ── Offers & volunteer selection ────────────────────────────────
def list_offers_for_owner(db: Session, account: Account, request_id: uuid.UUID) -> list[RequestOffer]:
    request = get_my_request(db, account, request_id)
    return list(
        db.scalars(
            select(RequestOffer)
            .where(RequestOffer.request_id == request.id)
            .order_by(RequestOffer.created_at.desc())
        ).all()
    )


def select_volunteer(
    db: Session, account: Account, request_id: uuid.UUID, offer_id: uuid.UUID
) -> Assignment:
    require_verified_citizen(db, account)
    request = lock_request_row(db, request_id)
    if request.citizen_id != account.id:
        raise NotFoundError("Request not found.", code="REQUEST_NOT_FOUND")

    now = utcnow()
    if request.status not in (RequestStatus.OPEN, RequestStatus.OFFERS_RECEIVED):
        raise ConflictError("This request is no longer accepting a volunteer selection.", code="INVALID_STATUS")
    if request.expires_at is not None and request.expires_at <= now:
        raise ConflictError("This request has expired.", code="REQUEST_EXPIRED")
    if active_assignment_for(db, request.id) is not None:
        raise ConflictError("A volunteer is already assigned to this request.", code="ALREADY_ASSIGNED")

    offer = db.scalar(
        select(RequestOffer).where(RequestOffer.id == offer_id, RequestOffer.request_id == request.id)
    )
    if offer is None:
        raise NotFoundError("Offer not found for this request.", code="OFFER_NOT_FOUND")
    if offer.status != OfferStatus.PENDING:
        raise ConflictError("This offer is no longer pending.", code="OFFER_NOT_PENDING")

    volunteer = db.get(Account, offer.volunteer_id)
    if volunteer is None or volunteer.role != AccountRole.VOLUNTEER or volunteer.status != AccountStatus.ACTIVE:
        raise ConflictError("The volunteer is no longer eligible.", code="VOLUNTEER_NOT_ELIGIBLE")

    # Re-check every hard requirement at the moment of selection (state may have changed).
    approved = db.scalar(
        select(IdentityVerification.id).where(
            IdentityVerification.account_id == volunteer.id,
            IdentityVerification.role == AccountRole.VOLUNTEER,
            IdentityVerification.status == VerificationStatus.APPROVED,
            or_(IdentityVerification.expires_at.is_(None), IdentityVerification.expires_at > now),
        )
    )
    if approved is None:
        raise ConflictError("The volunteer's verification is no longer valid.", code="VOLUNTEER_NOT_ELIGIBLE")
    profile = db.get(VolunteerProfile, volunteer.id)
    if profile is None:
        raise ConflictError("The volunteer's profile is missing.", code="VOLUNTEER_NOT_ELIGIBLE")
    eligibility = evaluate_request_for_volunteer(db, request, profile, now=now)
    if not eligibility.eligible:
        raise ConflictError(
            "The volunteer no longer meets the requirements for this request.",
            code="VOLUNTEER_NOT_ELIGIBLE",
            details={"reasons": eligibility.reasons},
        )

    offer.status = OfferStatus.SELECTED
    offer.responded_at = now

    other_offers = db.scalars(
        select(RequestOffer).where(
            RequestOffer.request_id == request.id,
            RequestOffer.id != offer.id,
            RequestOffer.status == OfferStatus.PENDING,
        )
    ).all()
    for other in other_offers:
        other.status = OfferStatus.REJECTED
        other.responded_at = now
        create_notification(
            db, other.volunteer_id, "offer.not_selected", "Another volunteer was selected",
            f"Thanks for offering to help with \"{request.title[:80]}\". The citizen selected someone else.",
            data={"request_id": str(request.id)},
        )

    assignment = Assignment(
        request_id=request.id,
        volunteer_id=offer.volunteer_id,
        offer_id=offer.id,
        status=AssignmentStatus.ASSIGNED,
        assigned_at=now,
    )
    db.add(assignment)
    request.status = RequestStatus.VOLUNTEER_CONFIRMED
    try:
        db.flush()
    except IntegrityError as exc:
        raise ConflictError("A volunteer is already assigned to this request.", code="ALREADY_ASSIGNED") from exc

    add_request_event(
        db, request, "offer.selected", actor_id=account.id,
        payload={"offer_id": str(offer.id), "assignment_id": str(assignment.id)},
    )
    add_request_event(
        db, request, "assignment.created", actor_id=account.id,
        payload={"assignment_id": str(assignment.id), "volunteer_id": str(volunteer.id)},
    )
    record_audit(
        db, "assignment.created", actor=account, entity_type="assignment", entity_id=assignment.id,
        details={"request_id": str(request.id), "volunteer_id": str(volunteer.id)},
    )

    # Requester details (name, age, exact location) become visible to the volunteer only now.
    requester_details = requester_details_read(db, request)
    location = request.location
    address_bits = [
        location.address_line if location else None,
        location.landmark if location else None,
        location.area_label if location else None,
        location.city if location else None,
    ]
    address_text = ", ".join(bit for bit in address_bits if bit)
    create_notification(
        db,
        volunteer.id,
        "task.assigned",
        "You have been selected",
        f"{account.full_name} selected you for \"{request.title[:80]}\". "
        f"Requester: {requester_details.full_name}"
        + (f" (age {requester_details.age})" if requester_details.age is not None else "")
        + (f", near {address_text}" if address_text else "")
        + ". Open the task to view exact details.",
        data={
            "assignment_id": str(assignment.id),
            "request_id": str(request.id),
            "requester_name": requester_details.full_name,
            "requester_age": requester_details.age,
            "latitude": location.latitude if location else None,
            "longitude": location.longitude if location else None,
            "address": address_text or None,
        },
    )
    create_notification(
        db,
        account.id,
        "request.volunteer_selected",
        "Volunteer confirmed",
        f"{volunteer.full_name.split(' ')[0]} will help with \"{request.title[:80]}\"."
        + (f" Volunteer ID: {profile.volunteer_code}." if profile.volunteer_code else ""),
        data={
            "request_id": str(request.id),
            "assignment_id": str(assignment.id),
            "volunteer_id": str(volunteer.id),
            "volunteer_code": profile.volunteer_code,
        },
    )
    enqueue_outbox(
        db,
        "realtime.event",
        {
            "account_ids": [str(account.id), str(volunteer.id)],
            "event": "assignment.created",
            "data": {"request_id": str(request.id), "assignment_id": str(assignment.id)},
        },
    )
    return assignment


def requester_details_read(db: Session, request: HelpRequest):
    from app.schemas.request import RequesterDetailsRead

    citizen = request.citizen or db.get(Account, request.citizen_id)
    profile = db.get(CitizenProfile, request.citizen_id)
    full_name = citizen.full_name if citizen is not None else "Citizen"
    age = None
    if profile is not None and profile.date_of_birth is not None:
        from app.core.time import age_years

        age = age_years(profile.date_of_birth)
    first_name = full_name.split(" ")[0] if full_name else "Citizen"
    return RequesterDetailsRead(full_name=full_name, age=age, first_name=first_name)


# ── Completion confirmation & feedback ──────────────────────────
def confirm_completion(db: Session, account: Account, request_id: uuid.UUID) -> dict:
    request = lock_request_row(db, request_id)
    if request.citizen_id != account.id:
        raise NotFoundError("Request not found.", code="REQUEST_NOT_FOUND")
    if request.status == RequestStatus.COMPLETED:
        raise ConflictError("This request is already completed.", code="ALREADY_COMPLETED")
    if request.status == RequestStatus.DISPUTED:
        raise ConflictError(
            "This task is under dispute review. An administrator will resolve it.", code="DISPUTE_OPEN"
        )
    assignment = db.scalar(
        select(Assignment)
        .where(Assignment.request_id == request.id)
        .order_by(Assignment.assigned_at.desc())
    )
    if assignment is None or assignment.volunteer_id == request.citizen_id:
        raise ConflictError("No assignment exists for this request.", code="NO_ASSIGNMENT")
    if assignment.status != AssignmentStatus.AWAITING_CONFIRMATION:
        raise ConflictError(
            "The volunteer has not marked this task as finished yet.", code="TASK_NOT_AWAITING_CONFIRMATION"
        )
    result = finalize_assignment_completion(
        db, request, assignment, actor_id=account.id, source="citizen_confirmed"
    )
    record_audit(
        db, "task.completed", actor=account, entity_type="assignment", entity_id=assignment.id,
        details={"request_id": str(request.id)},
    )
    return result


def submit_feedback(
    db: Session, account: Account, request_id: uuid.UUID, payload: FeedbackCreateRequest
) -> tuple[TaskFeedback, object | None]:
    request = lock_request_row(db, request_id)
    if request.citizen_id != account.id:
        raise NotFoundError("Request not found.", code="REQUEST_NOT_FOUND")
    if request.status != RequestStatus.COMPLETED:
        raise ConflictError("Feedback can only be submitted for completed requests.", code="REQUEST_NOT_COMPLETED")
    assignment = db.scalar(
        select(Assignment)
        .where(Assignment.request_id == request.id, Assignment.status == AssignmentStatus.COMPLETED)
        .order_by(Assignment.completed_at.desc(), Assignment.assigned_at.desc())
    )
    if assignment is None:
        raise ConflictError("No completed assignment exists for this request.", code="NO_COMPLETED_ASSIGNMENT")
    existing = db.scalar(select(TaskFeedback).where(TaskFeedback.assignment_id == assignment.id))
    if existing is not None:
        raise ConflictError("Feedback was already submitted for this task.", code="FEEDBACK_EXISTS")

    feedback = TaskFeedback(
        assignment_id=assignment.id,
        request_id=request.id,
        citizen_id=account.id,
        rating=payload.rating,
        comment=payload.comment,
        safety_issue_flag=payload.safety_issue_flag,
    )
    db.add(feedback)
    db.flush()

    bonus = award_feedback_bonus(db, assignment, request, feedback)
    add_request_event(
        db, request, "feedback.submitted", actor_id=account.id,
        payload={"assignment_id": str(assignment.id), "rating": payload.rating, "safety_flag": payload.safety_issue_flag},
    )
    create_notification(
        db,
        assignment.volunteer_id,
        "feedback.received",
        "New feedback received",
        f"{account.full_name.split(' ')[0]} rated your help {payload.rating}/5"
        + (f": \"{payload.comment[:160]}\"" if payload.comment else ".")
        + (f" You earned +{bonus.points} bonus points." if bonus is not None else ""),
        data={"request_id": str(request.id), "assignment_id": str(assignment.id), "rating": payload.rating},
    )

    if payload.safety_issue_flag:
        description = (
            f"Citizen flagged a safety concern after task \"{request.title[:120]}\" "
            f"(rating {payload.rating}/5)."
        )
        if payload.comment:
            description += f" Comment: {payload.comment[:1500]}"
        report = SafetyReport(
            reporter_id=account.id,
            reported_account_id=assignment.volunteer_id,
            request_id=request.id,
            assignment_id=assignment.id,
            category=SafetyCategory.SAFETY_CONCERN,
            description=description,
            severity=Severity.HIGH,
        )
        db.add(report)
        db.flush()
        notify_admins(
            db,
            "admin.safety_report",
            "Safety concern flagged in feedback",
            f"{account.full_name} flagged a safety issue on task \"{request.title[:80]}\" (rating {payload.rating}/5).",
            data={"safety_report_id": str(report.id), "assignment_id": str(assignment.id)},
        )
        record_audit(
            db, "safety_report.auto_created", actor=account, entity_type="safety_report",
            entity_id=report.id, details={"assignment_id": str(assignment.id)},
        )

    db.flush()
    return feedback, bonus


# ── Disputes ────────────────────────────────────────────────────
def create_dispute(db: Session, account: Account, request_id: uuid.UUID, reason: str) -> Dispute:
    request = lock_request_row(db, request_id)
    assignment = active_assignment_for(db, request.id)
    is_owner = request.citizen_id == account.id
    is_volunteer = assignment is not None and assignment.volunteer_id == account.id
    if not is_owner and not is_volunteer:
        raise NotFoundError("Request not found.", code="REQUEST_NOT_FOUND")
    if assignment is None:
        raise ConflictError("Only requests with an active assignment can be disputed.", code="NO_ACTIVE_ASSIGNMENT")
    existing = db.scalar(
        select(Dispute).where(
            Dispute.request_id == request.id,
            Dispute.status.in_([DisputeStatus.OPEN, DisputeStatus.UNDER_REVIEW]),
        )
    )
    if existing is not None:
        raise ConflictError("A dispute is already open for this request.", code="DISPUTE_EXISTS")

    now = utcnow()
    dispute = Dispute(
        request_id=request.id,
        assignment_id=assignment.id,
        raised_by_id=account.id,
        reason=reason.strip(),
        status=DisputeStatus.OPEN,
    )
    db.add(dispute)
    assignment.status = AssignmentStatus.DISPUTED
    request.status = RequestStatus.DISPUTED
    db.flush()
    add_request_event(
        db, request, "dispute.created", actor_id=account.id,
        payload={"dispute_id": str(dispute.id), "assignment_id": str(assignment.id)},
    )
    counterparty = assignment.volunteer_id if is_owner else request.citizen_id
    create_notification(
        db, counterparty, "dispute.opened", "A dispute was opened",
        f"A dispute was opened for \"{request.title[:80]}\". HelpX support will review it.",
        data={"request_id": str(request.id), "dispute_id": str(dispute.id)},
    )
    notify_admins(
        db,
        "admin.dispute_opened",
        "New dispute opened",
        f"{account.full_name} opened a dispute on request \"{request.title[:80]}\".",
        data={"dispute_id": str(dispute.id), "request_id": str(request.id), "assignment_id": str(assignment.id)},
    )
    record_audit(
        db, "dispute.created", actor=account, entity_type="dispute", entity_id=dispute.id,
        details={"request_id": str(request.id)},
    )
    return dispute


# ── Background jobs ─────────────────────────────────────────────
def expire_due_requests(db: Session, now: datetime | None = None) -> int:
    now = now or utcnow()
    due = db.scalars(
        select(HelpRequest)
        .where(
            HelpRequest.status.in_([RequestStatus.OPEN, RequestStatus.OFFERS_RECEIVED]),
            HelpRequest.expires_at.is_not(None),
            HelpRequest.expires_at <= now,
        )
        .limit(200)
    ).all()
    for request in due:
        request.status = RequestStatus.EXPIRED
        offers = db.scalars(
            select(RequestOffer).where(
                RequestOffer.request_id == request.id, RequestOffer.status == OfferStatus.PENDING
            )
        ).all()
        for offer in offers:
            offer.status = OfferStatus.EXPIRED
            offer.responded_at = now
        add_request_event(db, request, "request.expired", payload={"expired_at": now.isoformat()})
        create_notification(
            db, request.citizen_id, "request.expired", "Request expired",
            f"Your request \"{request.title[:80]}\" expired without a confirmed volunteer. You can create it again.",
            data={"request_id": str(request.id)},
        )
    if due:
        db.flush()
    return len(due)


# Re-export for assignments service without creating an import cycle.
__all__ = [
    "active_assignment_for",
    "cancel_request",
    "confirm_completion",
    "create_dispute",
    "create_request",
    "emergency_guidance",
    "expire_due_requests",
    "get_active_category_by_slug",
    "get_my_request",
    "get_request_or_404",
    "latest_assignment_for",
    "list_my_requests",
    "list_offers_for_owner",
    "lock_request_row",
    "rebroadcast_request",
    "request_events",
    "requester_details_read",
    "select_volunteer",
    "submit_feedback",
    "submit_request",
    "update_request",
    "validate_subcategory",
]
