"""Volunteer profile, feed, offers, assigned tasks, proof uploads and cancellation."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, time, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import (
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnprocessableError,
)
from app.core.time import age_years, utcnow
from app.models.account import Account
from app.models.enums import (
    ACTIVE_ASSIGNMENT_STATUSES,
    PRIORITY_ORDER,
    AccountRole,
    AssignmentStatus,
    OfferStatus,
    QualificationStatus,
    RequestStatus,
    ScanStatus,
)
from app.models.requests import Assignment, HelpRequest, RequestOffer, TaskFeedback, TaskProof
from app.models.taxonomy import HelpCategory
from app.models.volunteer import (
    Skill,
    VolunteerAvailabilitySlot,
    VolunteerPreferredCategory,
    VolunteerProfile,
    VolunteerQualification,
    VolunteerSkill,
)
from app.repositories.matching import (
    active_offer_count,
    find_open_requests_near,
    offers_by_volunteer_for_requests,
)
from app.schemas.request import (
    EligibilityRead,
    NearbyRequestDetailRead,
    NearbyRequestRead,
    OfferRead,
    ProofRead,
    TaskRead,
    VolunteerPublicRead,
)
from app.schemas.taxonomy import CategoryRead
from app.schemas.volunteer import (
    AvailabilitySlotRead,
    VolunteerProfileRead,
)
from app.services.accounts import (
    get_approved_verification,
    is_verified,
    is_minor_profile,
    permissions_for,
    require_verified_volunteer,
    volunteer_age,
)
from app.services.audit import record_audit
from app.services.events import add_request_event
from app.services.geo import haversine_km
from app.services.matching import (
    active_task_count,
    check_volunteer_eligibility,
    effective_qualifications,
    effective_skills,
    evaluate_request_for_volunteer,
    require_available_volunteer,
)
from app.services.notifications import create_notification, enqueue_outbox
from app.services.points import get_balance
from app.services.requests import (
    active_assignment_for,
    lock_request_row,
    rebroadcast_request,
    requester_details_read,
)
from app.services.settings import get_setting
from app.services.storage import (
    PROOF_CONTENT_TYPES,
    build_storage_key,
    get_storage,
    sanitise_filename,
    scan_stored_object,
)

logger = logging.getLogger(__name__)

PROOF_MAX_BYTES = 10 * 1024 * 1024


# ── Profile helpers ─────────────────────────────────────────────
def get_profile(db: Session, account: Account) -> VolunteerProfile:
    profile = db.get(VolunteerProfile, account.id)
    if profile is None:
        raise NotFoundError("Volunteer profile not found.", code="PROFILE_NOT_FOUND")
    return profile


def proof_is_acceptable(proof: TaskProof) -> bool:
    if proof.scan_status == ScanStatus.CLEAN:
        return True
    settings = get_settings()
    return (
        proof.scan_status == ScanStatus.UNSCANNED
        and settings.MALWARE_SCANNER == "none"
        and not settings.is_production
    )


def rating_stats_for(db: Session, volunteer_id: uuid.UUID) -> tuple[float | None, int]:
    row = db.execute(
        select(func.avg(TaskFeedback.rating), func.count(TaskFeedback.id))
        .join(Assignment, Assignment.id == TaskFeedback.assignment_id)
        .where(Assignment.volunteer_id == volunteer_id)
    ).one()
    count = int(row[1] or 0)
    if count == 0 or row[0] is None:
        return None, 0
    return round(float(row[0]), 2), count


def volunteer_public(db: Session, account_id: uuid.UUID) -> VolunteerPublicRead | None:
    account = db.get(Account, account_id)
    profile = db.get(VolunteerProfile, account_id)
    if account is None or profile is None:
        return None
    quals = effective_qualifications(profile)
    skills = effective_skills(profile, quals)
    qualifications_rows = db.scalars(
        select(VolunteerQualification).where(VolunteerQualification.volunteer_id == account_id)
    ).all()
    avg_rating, rating_count = rating_stats_for(db, account_id)
    parts = account.full_name.strip().split()
    return VolunteerPublicRead(
        account_id=account.id,
        first_name=parts[0] if parts else "Volunteer",
        volunteer_code=profile.volunteer_code,
        volunteer_type=profile.volunteer_type.value,
        is_minor=is_minor_profile(profile),
        completed_tasks_count=profile.completed_tasks_count,
        avg_rating=avg_rating,
        rating_count=rating_count,
        verified_qualifications=sorted(
            {
                q.qualification_type
                for q in qualifications_rows
                if q.status == QualificationStatus.APPROVED
                and (q.expires_at is None or q.expires_at > utcnow())
            }
        ),
        skills=sorted(skills),
    )


def build_volunteer_profile_read(db: Session, account: Account) -> VolunteerProfileRead:
    profile = get_profile(db, account)
    quals = effective_qualifications(profile)
    skills = effective_skills(profile, quals)
    approved_qual_rows = db.scalars(
        select(VolunteerQualification).where(
            VolunteerQualification.volunteer_id == account.id,
            VolunteerQualification.status == QualificationStatus.APPROVED,
        )
    ).all()
    now = utcnow()
    pending_count = (
        db.scalar(
            select(func.count(VolunteerQualification.id)).where(
                VolunteerQualification.volunteer_id == account.id,
                VolunteerQualification.status == QualificationStatus.PENDING,
            )
        )
        or 0
    )
    skill_rows = db.scalars(
        select(Skill).join(VolunteerSkill, VolunteerSkill.skill_id == Skill.id).where(
            VolunteerSkill.volunteer_id == account.id
        )
    ).all()
    preferred_slugs = [
        row[0]
        for row in db.execute(
            select(HelpCategory.slug)
            .join(VolunteerPreferredCategory, VolunteerPreferredCategory.category_id == HelpCategory.id)
            .where(VolunteerPreferredCategory.volunteer_id == account.id)
        ).all()
    ]
    avg_rating, rating_count = rating_stats_for(db, account.id)
    age = volunteer_age(profile)
    permissions = permissions_for(db, account)
    return VolunteerProfileRead(
        account_id=account.id,
        full_name=account.full_name,
        volunteer_type=profile.volunteer_type,
        volunteer_code=profile.volunteer_code,
        date_of_birth=profile.date_of_birth,
        age=age,
        is_minor=is_minor_profile(profile),
        institution_id=profile.institution_id,
        guardian_consent=profile.guardian_consent,
        verified=is_verified(db, account),
        is_available=profile.is_available,
        service_radius_km=profile.service_radius_km,
        city=profile.city,
        languages=list(profile.languages or []),
        completed_tasks_count=profile.completed_tasks_count,
        sos_opt_in=profile.sos_opt_in,
        sos_eligible=bool(permissions["can_receive_sos_alerts"]) and bool(profile.sos_opt_in),
        leaderboard_opt_in=profile.leaderboard_opt_in,
        preferred_category_slugs=sorted(preferred_slugs),
        skills=skill_rows,
        approved_qualifications=sorted(
            {
                q.qualification_type
                for q in approved_qual_rows
                if q.expires_at is None or q.expires_at > now
            }
        ),
        pending_qualifications_count=int(pending_count),
        has_location=profile.current_lat is not None and profile.current_lng is not None,
        location_updated_at=profile.location_updated_at,
        avg_rating=avg_rating,
        rating_count=rating_count,
        points_balance=get_balance(db, account.id),
        active_tasks_count=active_task_count(db, account.id),
    )


def update_volunteer_profile(db: Session, account: Account, payload) -> VolunteerProfile:
    profile = get_profile(db, account)
    fields = payload.model_fields_set
    if payload.sos_opt_in is True:
        if not is_verified(db, account):
            raise ForbiddenError(
                "Verification must be approved before opting in to SOS alerts.", code="VERIFICATION_REQUIRED"
            )
        if is_minor_profile(profile):
            raise ForbiddenError(
                "SOS alert recipients must be adults (18+).", code="MINOR_NOT_ELIGIBLE_FOR_SOS"
            )
    if payload.leaderboard_opt_in is True:
        if is_minor_profile(profile):
            raise ForbiddenError(
                "Volunteers under 18 cannot appear on the public leaderboard.", code="MINOR_NOT_ELIGIBLE"
            )
        if not is_verified(db, account):
            raise ForbiddenError(
                "Verification must be approved before joining the leaderboard.", code="VERIFICATION_REQUIRED"
            )
    if "is_available" in fields and payload.is_available is not None:
        profile.is_available = payload.is_available
    if "service_radius_km" in fields and payload.service_radius_km is not None:
        max_radius = get_settings().MAX_SERVICE_RADIUS_KM
        if payload.service_radius_km > max_radius:
            raise UnprocessableError(
                f"service_radius_km cannot exceed {max_radius} km.", code="INVALID_SERVICE_RADIUS"
            )
        profile.service_radius_km = float(payload.service_radius_km)
    if "city" in fields:
        profile.city = (payload.city or "").strip()[:80] or None
    if "languages" in fields and payload.languages is not None:
        profile.languages = [str(lang).strip().lower()[:16] for lang in payload.languages if str(lang).strip()][:8]
    if "sos_opt_in" in fields and payload.sos_opt_in is not None:
        profile.sos_opt_in = payload.sos_opt_in
    if "leaderboard_opt_in" in fields and payload.leaderboard_opt_in is not None:
        profile.leaderboard_opt_in = payload.leaderboard_opt_in
    if "preferred_category_slugs" in fields and payload.preferred_category_slugs is not None:
        slugs = list(dict.fromkeys(s.strip().lower() for s in payload.preferred_category_slugs if s.strip()))
        categories = db.scalars(
            select(HelpCategory).where(HelpCategory.slug.in_(slugs), HelpCategory.is_active.is_(True))
        ).all() if slugs else []
        found = {c.slug for c in categories}
        missing = [slug for slug in slugs if slug not in found]
        if missing:
            raise UnprocessableError(
                "Unknown category slug(s).", code="INVALID_CATEGORY", details={"unknown": missing}
            )
        db.execute(delete(VolunteerPreferredCategory).where(VolunteerPreferredCategory.volunteer_id == account.id))
        now = utcnow()
        for category in categories:
            db.add(
                VolunteerPreferredCategory(
                    volunteer_id=account.id, category_id=category.id, created_at=now
                )
            )
    db.flush()
    return profile


def list_skill_catalog(db: Session) -> list[Skill]:
    return list(db.scalars(select(Skill).where(Skill.is_active.is_(True)).order_by(Skill.name.asc())).all())


def set_volunteer_skills(db: Session, account: Account, codes: list[str]) -> list[Skill]:
    profile = get_profile(db, account)
    wanted = list(dict.fromkeys(c.strip().lower() for c in codes if c.strip()))
    if not wanted:
        raise UnprocessableError("Select at least one skill.", code="SKILLS_REQUIRED")
    skills = db.scalars(select(Skill).where(Skill.code.in_(wanted), Skill.is_active.is_(True))).all()
    found = {s.code for s in skills}
    missing = [code for code in wanted if code not in found]
    if missing:
        raise UnprocessableError("Unknown skill code(s).", code="INVALID_SKILL", details={"unknown": missing})

    qualifications = effective_qualifications(profile)
    for skill in skills:
        if skill.qualification_type and skill.qualification_type not in qualifications:
            raise UnprocessableError(
                f"The skill '{skill.name}' requires an approved, unexpired '{skill.qualification_type}' qualification.",
                code="QUALIFICATION_REQUIRED",
                details={"skill": skill.code, "qualification_type": skill.qualification_type},
            )
    db.execute(delete(VolunteerSkill).where(VolunteerSkill.volunteer_id == account.id))
    now = utcnow()
    for skill in skills:
        db.add(VolunteerSkill(volunteer_id=account.id, skill_id=skill.id, verified=False, created_at=now))
    db.flush()
    record_audit(
        db, "volunteer.skills_updated", actor=account, entity_type="volunteer_profile", entity_id=account.id,
        details={"skills": sorted(s.code for s in skills)},
    )
    return list(skills)


def replace_availability(db: Session, account: Account, slots) -> list[VolunteerAvailabilitySlot]:
    get_profile(db, account)
    parsed: list[tuple[int, time, time]] = []
    for slot in slots:
        try:
            start = time.fromisoformat(slot.start_time)
            end = time.fromisoformat(slot.end_time)
        except ValueError as exc:
            raise UnprocessableError("Times must be HH:MM (24h).", code="INVALID_TIME") from exc
        if end <= start:
            raise UnprocessableError("end_time must be after start_time.", code="INVALID_TIME_RANGE")
        parsed.append((slot.weekday, start, end))
    db.execute(delete(VolunteerAvailabilitySlot).where(VolunteerAvailabilitySlot.volunteer_id == account.id))
    created: list[VolunteerAvailabilitySlot] = []
    for weekday, start, end in parsed[:28]:
        row = VolunteerAvailabilitySlot(volunteer_id=account.id, weekday=weekday, start_time=start, end_time=end)
        db.add(row)
        created.append(row)
    db.flush()
    return created


def list_availability(db: Session, account: Account) -> list[VolunteerAvailabilitySlot]:
    return list(
        db.scalars(
            select(VolunteerAvailabilitySlot)
            .where(VolunteerAvailabilitySlot.volunteer_id == account.id)
            .order_by(VolunteerAvailabilitySlot.weekday.asc(), VolunteerAvailabilitySlot.start_time.asc())
        ).all()
    )


def update_location(db: Session, account: Account, latitude: float, longitude: float) -> VolunteerProfile:
    profile = get_profile(db, account)
    now = utcnow()
    profile.current_lat = float(latitude)
    profile.current_lng = float(longitude)
    profile.location_updated_at = now
    db.flush()
    return profile


# ── Nearby feed ─────────────────────────────────────────────────
def _require_feed_access(db: Session, account: Account) -> VolunteerProfile:
    require_verified_volunteer(db, account)
    profile = get_profile(db, account)
    if profile.current_lat is None or profile.current_lng is None or profile.location_updated_at is None:
        raise ConflictError(
            "Set your current approximate location before browsing nearby requests.",
            code="LOCATION_REQUIRED",
        )
    return profile


def _feed_item(
    db: Session,
    request: HelpRequest,
    *,
    distance_km: float,
    profile: VolunteerProfile,
    qualifications: set[str],
    skills: set[str],
    now: datetime,
    active_tasks: int,
    max_active: int,
    radius_km: float,
    offer: RequestOffer | None,
) -> tuple[NearbyRequestRead, EligibilityRead, RequestOffer | None]:
    category = request.category
    location = request.location
    check = check_volunteer_eligibility(
        profile=profile,
        qualifications=qualifications,
        skills=skills,
        category=category,
        subcategory=request.subcategory,
        now=now,
        active_tasks=active_tasks,
        max_active=max_active,
        distance_km=distance_km,
        radius_km=radius_km,
    )
    approx = None
    if location is not None:
        from app.schemas.common import ApproxLocationRead

        approx = ApproxLocationRead(
            public_latitude=location.public_latitude,
            public_longitude=location.public_longitude,
            area_label=location.area_label,
            city=location.city,
            state=location.state,
        )
    return NearbyRequestRead(
        id=request.id,
        title=request.title,
        description=request.description,
        category=CategoryRead.model_validate(category) if category is not None else None,
        subcategory=request.subcategory,
        priority_tier=request.priority_tier,
        urgency=request.urgency,
        when_needed=request.when_needed,
        scheduled_for=request.scheduled_for,
        approx_location=approx,
        distance_km=round(distance_km, 2),
        required_skills=list(check.requirements.required_skills),
        required_qualifications=list(check.requirements.required_qualifications),
        posted_at=request.submitted_at or request.created_at,
        expires_at=request.expires_at,
        my_offer_status=offer.status if offer is not None else None,
    ), EligibilityRead(
        eligible=check.eligible, reasons=check.reasons, requirements=check.requirements.to_dict()
    ), offer


def nearby_requests(
    db: Session, account: Account, *, page: int = 1, page_size: int = 20
) -> tuple[list[tuple[NearbyRequestRead, EligibilityRead, RequestOffer | None]], int]:
    profile = _require_feed_access(db, account)
    now = utcnow()
    radius = float(profile.service_radius_km)
    rows = find_open_requests_near(
        db, lat=profile.current_lat, lng=profile.current_lng, radius_km=radius, now=now, limit=500
    )
    rows = [r for r in rows if r.citizen_id != account.id and r.category is not None and r.category.is_active]
    offers = offers_by_volunteer_for_requests(db, account.id, [r.id for r in rows])
    qualifications = effective_qualifications(profile, now)
    skills = effective_skills(profile, qualifications)
    active_tasks = active_task_count(db, account.id)
    max_active = int(get_setting(db, "max_active_tasks_per_volunteer"))

    enriched = []
    for request in rows:
        location = request.location
        if location is None:
            continue
        distance = haversine_km(
            profile.current_lat, profile.current_lng, location.latitude, location.longitude
        )
        if distance > min(radius, float(profile.service_radius_km)) + 1e-6:
            continue
        enriched.append((request, distance))
    enriched.sort(
        key=lambda item: (
            -PRIORITY_ORDER[item[0].priority_tier],
            item[1],
            -(item[0].submitted_at.timestamp() if item[0].submitted_at else 0.0),
        )
    )
    total = len(enriched)
    start = (page - 1) * page_size
    page_items = enriched[start : start + page_size]
    results = []
    for request, distance in page_items:
        offer = offers.get(request.id)
        item, eligibility, _ = _feed_item(
            db,
            request,
            distance_km=distance,
            profile=profile,
            qualifications=qualifications,
            skills=skills,
            now=now,
            active_tasks=active_tasks,
            max_active=max_active,
            radius_km=radius,
            offer=offer,
        )
        results.append((item, eligibility, offer))
    return results, total


def nearby_request_detail(
    db: Session, account: Account, request_id: uuid.UUID
) -> tuple[NearbyRequestDetailRead, HelpRequest]:
    profile = _require_feed_access(db, account)
    request = db.get(HelpRequest, request_id)
    if request is None:
        raise NotFoundError("Request not found.", code="REQUEST_NOT_FOUND")
    now = utcnow()
    if request.status not in (RequestStatus.OPEN, RequestStatus.OFFERS_RECEIVED):
        raise ConflictError("This request is no longer open for offers.", code="REQUEST_NOT_OPEN")
    if request.expires_at is not None and request.expires_at <= now:
        raise ConflictError("This request has expired.", code="REQUEST_EXPIRED")
    if request.location is None or request.category is None:
        raise NotFoundError("Request not found.", code="REQUEST_NOT_FOUND")

    distance = haversine_km(
        profile.current_lat, profile.current_lng, request.location.latitude, request.location.longitude
    )
    radius = float(profile.service_radius_km)
    offer = db.scalar(
        select(RequestOffer).where(
            RequestOffer.request_id == request.id, RequestOffer.volunteer_id == account.id
        )
    )
    qualifications = effective_qualifications(profile, now)
    skills = effective_skills(profile, qualifications)
    item, eligibility, _ = _feed_item(
        db,
        request,
        distance_km=distance,
        profile=profile,
        qualifications=qualifications,
        skills=skills,
        now=now,
        active_tasks=active_task_count(db, account.id),
        max_active=int(get_setting(db, "max_active_tasks_per_volunteer")),
        radius_km=radius,
        offer=offer,
    )
    detail = NearbyRequestDetailRead(
        **item.model_dump(),
        eligibility=eligibility,
        my_offer=OfferRead.model_validate(offer) if offer is not None else None,
    )
    return detail, request


# ── Offers ──────────────────────────────────────────────────────
def create_offer(
    db: Session, account: Account, request_id: uuid.UUID, message: str | None
) -> RequestOffer:
    require_verified_volunteer(db, account)
    profile = get_profile(db, account)
    require_available_volunteer(profile)
    request = lock_request_row(db, request_id)
    now = utcnow()
    if request.citizen_id == account.id:
        raise ForbiddenError("You cannot offer help on your own request.", code="SELF_OFFER_FORBIDDEN")
    if request.status not in (RequestStatus.OPEN, RequestStatus.OFFERS_RECEIVED):
        raise ConflictError("This request is no longer open for offers.", code="REQUEST_NOT_OPEN")
    if request.expires_at is not None and request.expires_at <= now:
        raise ConflictError("This request has expired.", code="REQUEST_EXPIRED")

    eligibility = evaluate_request_for_volunteer(db, request, profile, now=now)
    if not eligibility.eligible:
        raise ForbiddenError(
            "You do not meet the requirements for this request yet.",
            code="NOT_ELIGIBLE",
            details={"reasons": eligibility.reasons, "requirements": eligibility.requirements.to_dict()},
        )

    existing = db.scalar(
        select(RequestOffer).where(
            RequestOffer.request_id == request.id, RequestOffer.volunteer_id == account.id
        )
    )
    clean_message = (message or "").strip()[:500] or None
    if existing is not None:
        if existing.status == OfferStatus.PENDING:
            raise ConflictError("You already have a pending offer for this request.", code="OFFER_EXISTS")
        if existing.status in (OfferStatus.SELECTED, OfferStatus.REJECTED):
            raise ConflictError("You cannot offer again on this request.", code="OFFER_NOT_ALLOWED")
        # Withdrawn / expired offers may be re-submitted.
        existing.status = OfferStatus.PENDING
        existing.message = clean_message
        existing.responded_at = None
        offer = existing
    else:
        offer = RequestOffer(
            request_id=request.id,
            volunteer_id=account.id,
            message=clean_message,
            status=OfferStatus.PENDING,
        )
        db.add(offer)
    if request.status == RequestStatus.OPEN:
        request.status = RequestStatus.OFFERS_RECEIVED
    try:
        db.flush()
    except Exception as exc:  # unique constraint race
        from sqlalchemy.exc import IntegrityError

        if isinstance(exc, IntegrityError):
            raise ConflictError("You already have a pending offer for this request.", code="OFFER_EXISTS") from exc
        raise

    add_request_event(
        db, request, "offer.created", actor_id=account.id, payload={"offer_id": str(offer.id)}
    )
    create_notification(
        db,
        request.citizen_id,
        "request.new_offer",
        "New volunteer offer",
        f"A verified volunteer offered to help with \"{request.title[:80]}\"."
        + (f" Message: {clean_message[:120]}" if clean_message else ""),
        data={"request_id": str(request.id), "offer_id": str(offer.id)},
    )
    enqueue_outbox(
        db,
        "realtime.event",
        {
            "account_ids": [str(request.citizen_id)],
            "event": "offer.created",
            "data": {"request_id": str(request.id), "offer_id": str(offer.id)},
        },
    )
    return offer


def withdraw_offer(db: Session, account: Account, offer_id: uuid.UUID) -> RequestOffer:
    offer = db.get(RequestOffer, offer_id)
    if offer is None or offer.volunteer_id != account.id:
        raise NotFoundError("Offer not found.", code="OFFER_NOT_FOUND")
    if offer.status != OfferStatus.PENDING:
        raise ConflictError("Only pending offers can be withdrawn.", code="OFFER_NOT_PENDING")
    request = lock_request_row(db, offer.request_id)
    now = utcnow()
    offer.status = OfferStatus.WITHDRAWN
    offer.responded_at = now
    db.flush()
    if request.status == RequestStatus.OFFERS_RECEIVED:
        remaining = db.scalar(
            select(func.count(RequestOffer.id)).where(
                RequestOffer.request_id == request.id, RequestOffer.status == OfferStatus.PENDING
            )
        )
        if not remaining:
            request.status = RequestStatus.OPEN
    add_request_event(db, request, "offer.withdrawn", actor_id=account.id, payload={"offer_id": str(offer.id)})
    return offer


# ── Tasks ───────────────────────────────────────────────────────
def _load_task(db: Session, account: Account, assignment_id: uuid.UUID) -> Assignment:
    assignment = db.get(Assignment, assignment_id)
    if assignment is None:
        raise NotFoundError("Task not found.", code="TASK_NOT_FOUND")
    if account.role != AccountRole.ADMIN and assignment.volunteer_id != account.id:
        raise NotFoundError("Task not found.", code="TASK_NOT_FOUND")
    return assignment


def task_read_model(
    db: Session, assignment: Assignment, *, include_requester: bool = True, include_feedback: bool = True
) -> TaskRead:
    from app.schemas.request import FeedbackRead
    from app.services.presenters import request_read as build_request_read

    request = assignment.request
    proofs = list(
        db.scalars(
            select(TaskProof)
            .where(TaskProof.assignment_id == assignment.id)
            .order_by(TaskProof.created_at.asc())
        ).all()
    )
    feedback = None
    if include_feedback:
        feedback_row = db.scalar(select(TaskFeedback).where(TaskFeedback.assignment_id == assignment.id))
        feedback = FeedbackRead.model_validate(feedback_row) if feedback_row is not None else None
    requester = requester_details_read(db, request) if include_requester else None

    req_read = build_request_read(db, request, exact=True)
    return TaskRead(
        id=assignment.id,
        request_id=assignment.request_id,
        status=assignment.status,
        assigned_at=assignment.assigned_at,
        started_at=assignment.started_at,
        finished_at=assignment.finished_at,
        completed_at=assignment.completed_at,
        canceled_at=assignment.canceled_at,
        cancel_reason=assignment.cancel_reason,
        duration_minutes=assignment.duration_minutes,
        request=req_read,
        volunteer=None,
        requester=requester,
        proofs=[
            ProofRead.model_validate(p).model_copy(update={"url": proof_download_url(db, p)})
            for p in proofs
        ],
        feedback=feedback,
    )


def list_tasks(
    db: Session, account: Account, *, active: bool | None = None, page: int = 1, page_size: int = 20
) -> tuple[list[Assignment], int]:
    conditions = [Assignment.volunteer_id == account.id]
    if active is True:
        conditions.append(Assignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES))
    elif active is False:
        conditions.append(
            Assignment.status.in_([AssignmentStatus.COMPLETED, AssignmentStatus.CANCELED])
        )
    base = select(Assignment).where(*conditions)
    total = int(db.scalar(select(func.count()).select_from(base.subquery())) or 0)
    items = db.scalars(
        base.order_by(Assignment.assigned_at.desc(), Assignment.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).unique().all()
    return list(items), total


def get_task(db: Session, account: Account, assignment_id: uuid.UUID) -> Assignment:
    return _load_task(db, account, assignment_id)


def start_task(db: Session, account: Account, assignment_id: uuid.UUID) -> Assignment:
    assignment = _load_task(db, account, assignment_id)
    if assignment.volunteer_id != account.id:
        raise ForbiddenError("Only the assigned volunteer can start this task.", code="ROLE_FORBIDDEN")
    request = lock_request_row(db, assignment.request_id)
    assignment = db.get(Assignment, assignment_id)
    if assignment.status != AssignmentStatus.ASSIGNED:
        raise ConflictError("Only an assigned task can be started.", code="INVALID_STATUS")
    if request.status == RequestStatus.DISPUTED:
        raise ConflictError("This task is under dispute review.", code="DISPUTE_OPEN")
    now = utcnow()
    assignment.status = AssignmentStatus.IN_PROGRESS
    assignment.started_at = now
    request.status = RequestStatus.IN_PROGRESS
    db.flush()
    add_request_event(
        db, request, "assignment.started", actor_id=account.id, payload={"assignment_id": str(assignment.id)}
    )
    create_notification(
        db, request.citizen_id, "task.started", "Volunteer started the task",
        f"Your volunteer started working on \"{request.title[:80]}\".",
        data={"request_id": str(request.id), "assignment_id": str(assignment.id)},
    )
    enqueue_outbox(
        db, "realtime.event",
        {
            "account_ids": [str(request.citizen_id)],
            "event": "task.started",
            "data": {"request_id": str(request.id), "assignment_id": str(assignment.id)},
        },
    )
    return assignment


def create_proof_upload(db: Session, account: Account, assignment_id: uuid.UUID, payload):
    assignment = _load_task(db, account, assignment_id)
    if assignment.volunteer_id != account.id:
        raise ForbiddenError("Only the assigned volunteer can upload proof.", code="ROLE_FORBIDDEN")
    if assignment.status != AssignmentStatus.IN_PROGRESS:
        raise ConflictError(
            "Start the task before uploading completion photos.", code="INVALID_STATUS"
        )
    if payload.content_type not in PROOF_CONTENT_TYPES:
        raise UnprocessableError(
            "Unsupported photo type. Allowed: JPEG, PNG, WebP.", code="UNSUPPORTED_FILE_TYPE"
        )
    settings = get_settings()
    if payload.size_bytes > PROOF_MAX_BYTES:
        raise UnprocessableError("Photo exceeds the 10 MB limit.", code="FILE_TOO_LARGE")
    existing = db.scalar(
        select(func.count(TaskProof.id)).where(TaskProof.assignment_id == assignment.id)
    )
    if int(existing or 0) >= settings.MAX_PROOF_PHOTOS:
        raise ConflictError(
            f"At most {settings.MAX_PROOF_PHOTOS} completion photos are allowed per task.",
            code="PROOF_LIMIT_REACHED",
        )
    extension = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}[payload.content_type]
    proof_id = uuid.uuid4()
    storage_key = build_storage_key(
        "proofs", account.id, str(assignment.id), f"{proof_id}{extension}"
    )
    storage = get_storage()
    ticket = storage.create_upload_url(storage_key, payload.content_type, settings.UPLOAD_URL_TTL_SECONDS)
    proof = TaskProof(
        id=proof_id,
        assignment_id=assignment.id,
        uploaded_by_id=account.id,
        storage_key=storage_key,
        content_type=payload.content_type,
        size_bytes=0,
        caption=(payload.caption or "").strip()[:200] or None,
        scan_status=ScanStatus.PENDING,
    )
    db.add(proof)
    db.flush()
    return proof, ticket, settings.UPLOAD_URL_TTL_SECONDS


def complete_proof_upload(db: Session, account: Account, proof_id: uuid.UUID) -> TaskProof:
    proof = db.get(TaskProof, proof_id)
    if proof is None:
        raise NotFoundError("Proof not found.", code="PROOF_NOT_FOUND")
    assignment = _load_task(db, account, proof.assignment_id)
    if assignment.volunteer_id != account.id:
        raise ForbiddenError("Only the assigned volunteer can complete this upload.", code="ROLE_FORBIDDEN")
    if assignment.status not in (AssignmentStatus.IN_PROGRESS, AssignmentStatus.AWAITING_CONFIRMATION):
        raise ConflictError("This task is no longer accepting proof uploads.", code="INVALID_STATUS")
    if proof.scan_status != ScanStatus.PENDING:
        return proof  # idempotent retry

    settings = get_settings()
    storage = get_storage()
    meta = storage.head(proof.storage_key)
    if meta is None:
        raise ConflictError("The photo has not been uploaded to the signed URL yet.", code="UPLOAD_NOT_FOUND")
    if meta.size_bytes <= 0:
        raise UnprocessableError("Uploaded photo is empty.", code="EMPTY_FILE")
    if meta.size_bytes > PROOF_MAX_BYTES:
        try:
            storage.delete(proof.storage_key)
        except Exception:  # pragma: no cover
            logger.warning("could not delete oversized proof %s", proof.storage_key)
        raise UnprocessableError("Uploaded photo exceeds the 10 MB limit.", code="FILE_TOO_LARGE")

    scan = scan_stored_object(storage, proof.storage_key, PROOF_MAX_BYTES)
    proof.size_bytes = meta.size_bytes
    proof.scan_status = scan.status
    if scan.status == ScanStatus.INFECTED:
        try:
            storage.delete(proof.storage_key)
        except Exception:  # pragma: no cover
            logger.warning("could not delete infected proof %s", proof.storage_key)
        create_notification(
            db, account.id, "task.proof_rejected", "Photo rejected by security scan",
            "One of your completion photos failed our security scan. Please upload another photo.",
            data={"proof_id": str(proof.id), "assignment_id": str(assignment.id)},
        )
    db.flush()
    add_request_event(
        db, assignment.request, "assignment.proof_uploaded", actor_id=account.id,
        payload={"proof_id": str(proof.id), "scan_status": scan.status.value},
    )
    record_audit(
        db, "task_proof.uploaded", actor=account, entity_type="task_proof", entity_id=proof.id,
        details={"assignment_id": str(assignment.id), "scan_status": scan.status.value},
    )
    return proof


def proof_download_url(db: Session, proof: TaskProof) -> str | None:
    if not proof_is_acceptable(proof):
        return None
    settings = get_settings()
    return get_storage().create_download_url(
        proof.storage_key, settings.DOWNLOAD_URL_TTL_SECONDS, filename=sanitise_filename(proof.storage_key.split("/")[-1])
    )


def finish_task(db: Session, account: Account, assignment_id: uuid.UUID, note: str | None) -> Assignment:
    assignment = _load_task(db, account, assignment_id)
    if assignment.volunteer_id != account.id:
        raise ForbiddenError("Only the assigned volunteer can finish this task.", code="ROLE_FORBIDDEN")
    request = lock_request_row(db, assignment.request_id)
    assignment = db.get(Assignment, assignment_id)
    if assignment.status != AssignmentStatus.IN_PROGRESS:
        raise ConflictError("Only an in-progress task can be marked finished.", code="INVALID_STATUS")
    if request.status == RequestStatus.DISPUTED:
        raise ConflictError("This task is under dispute review.", code="DISPUTE_OPEN")

    if get_setting(db, "task_proof_required"):
        proofs = db.scalars(select(TaskProof).where(TaskProof.assignment_id == assignment.id)).all()
        acceptable = [p for p in proofs if proof_is_acceptable(p)]
        if not acceptable:
            raise ConflictError(
                "Upload at least one clear completion photo (and wait for it to finish processing) before finishing.",
                code="PROOF_REQUIRED",
                details={"uploaded": len(proofs), "acceptable": 0},
            )

    now = utcnow()
    if assignment.started_at is None:
        assignment.started_at = now
    assignment.status = AssignmentStatus.AWAITING_CONFIRMATION
    assignment.finished_at = now
    request.status = RequestStatus.AWAITING_COMPLETION_CONFIRMATION
    db.flush()
    clean_note = (note or "").strip()[:500] or None
    add_request_event(
        db, request, "assignment.finished", actor_id=account.id,
        payload={"assignment_id": str(assignment.id), "note": clean_note},
    )
    create_notification(
        db, request.citizen_id, "task.awaiting_confirmation", "Volunteer marked the task finished",
        f"Your volunteer marked \"{request.title[:80]}\" as finished. Please review and confirm completion"
        + (" — a completion photo is attached." if not clean_note else f". Note: {clean_note[:120]}"),
        data={"request_id": str(request.id), "assignment_id": str(assignment.id)},
    )
    enqueue_outbox(
        db, "realtime.event",
        {
            "account_ids": [str(request.citizen_id)],
            "event": "task.awaiting_confirmation",
            "data": {"assignment_id": str(assignment.id), "request_id": str(request.id)},
        },
    )
    return assignment


def cancel_task(db: Session, account: Account, assignment_id: uuid.UUID, reason: str) -> Assignment:
    assignment = _load_task(db, account, assignment_id)
    if assignment.volunteer_id != account.id:
        raise ForbiddenError("Only the assigned volunteer can cancel this task.", code="ROLE_FORBIDDEN")
    request = lock_request_row(db, assignment.request_id)
    assignment = db.get(Assignment, assignment_id)
    if assignment.status not in (AssignmentStatus.ASSIGNED, AssignmentStatus.IN_PROGRESS):
        raise ConflictError(
            "This task can no longer be canceled by the volunteer.", code="INVALID_STATUS"
        )
    now = utcnow()
    clean_reason = reason.strip()[:300]
    assignment.status = AssignmentStatus.CANCELED
    assignment.canceled_at = now
    assignment.canceled_by_id = account.id
    assignment.cancel_reason = clean_reason

    # Re-open the request so the citizen can find another volunteer.
    request.status = RequestStatus.OPEN
    expiry_hours = int(get_setting(db, "request_expiry_hours"))
    if request.expires_at is None or request.expires_at <= now:
        request.expires_at = now + timedelta(hours=expiry_hours)
    request.submitted_at = request.submitted_at or now
    db.flush()

    add_request_event(
        db, request, "assignment.canceled", actor_id=account.id,
        payload={"assignment_id": str(assignment.id), "reason": clean_reason},
    )
    add_request_event(
        db, request, "request.reopened", actor_id=account.id,
        payload={"reason": "volunteer_canceled"},
    )
    create_notification(
        db, request.citizen_id, "task.volunteer_canceled", "Volunteer canceled the task",
        f"The volunteer canceled \"{request.title[:80]}\" ({clean_reason[:120]}). "
        "Your request is open again and we are notifying other volunteers.",
        data={"request_id": str(request.id), "assignment_id": str(assignment.id)},
    )
    rebroadcast_request(db, request, exclude_volunteer_ids={account.id})
    enqueue_outbox(
        db, "realtime.event",
        {
            "account_ids": [str(request.citizen_id)],
            "event": "task.canceled",
            "data": {"assignment_id": str(assignment.id), "request_id": str(request.id)},
        },
    )
    return assignment
