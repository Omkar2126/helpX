"""Database queries for volunteer matching and the nearby request feed.

Geo pre-filtering uses plain latitude/longitude columns: a conservative
bounding box narrows candidates through normal composite B-tree indexes
(``ix_volunteer_profiles_location``, ``ix_request_locations_coords``), then the
exact great-circle distance is checked in Python with haversine. The same SQL
runs on MySQL 8.4 (production) and SQLite (tests).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.config import get_settings
from app.core.time import utcnow, years_before
from app.models.account import Account
from app.models.enums import (
    ACTIVE_ASSIGNMENT_STATUSES,
    PRIORITY_ORDER,
    AccountRole,
    AccountStatus,
    AssignmentStatus,
    OfferStatus,
    PriorityTier,
    QualificationStatus,
    RequestStatus,
    RiskLevel,
    VerificationStatus,
)
from app.models.requests import (
    Assignment,
    HelpRequest,
    RequestLocation,
    RequestOffer,
    TaskFeedback,
)
from app.models.taxonomy import HelpCategory
from app.models.verification import IdentityVerification
from app.models.volunteer import (
    Skill,
    VolunteerPreferredCategory,
    VolunteerProfile,
    VolunteerQualification,
    VolunteerSkill,
)
from app.services.geo import bounding_box, haversine_km
from app.services.requirements import EligibilityRequirements, get_requirements


@dataclass
class Candidate:
    profile: VolunteerProfile
    account: Account
    distance_km: float
    active_tasks: int
    avg_rating: float | None
    rating_count: int


def _approved_verification_exists(now: datetime):
    return (
        select(IdentityVerification.id)
        .where(
            IdentityVerification.account_id == VolunteerProfile.account_id,
            IdentityVerification.role == AccountRole.VOLUNTEER,
            IdentityVerification.status == VerificationStatus.APPROVED,
            or_(IdentityVerification.expires_at.is_(None), IdentityVerification.expires_at > now),
        )
        .exists()
    )


def _qualification_exists(qualification_type: str, now: datetime):
    return (
        select(VolunteerQualification.id)
        .where(
            VolunteerQualification.volunteer_id == VolunteerProfile.account_id,
            VolunteerQualification.qualification_type == qualification_type,
            VolunteerQualification.status == QualificationStatus.APPROVED,
            or_(VolunteerQualification.expires_at.is_(None), VolunteerQualification.expires_at > now),
        )
        .exists()
    )


def _skill_exists(skill_code: str, now: datetime):
    qualification_matches = (
        select(VolunteerQualification.id)
        .where(
            VolunteerQualification.volunteer_id == VolunteerProfile.account_id,
            VolunteerQualification.qualification_type == Skill.qualification_type,
            VolunteerQualification.status == QualificationStatus.APPROVED,
            or_(VolunteerQualification.expires_at.is_(None), VolunteerQualification.expires_at > now),
        )
        .exists()
    )
    return (
        select(VolunteerSkill.id)
        .join(Skill, Skill.id == VolunteerSkill.skill_id)
        .where(
            VolunteerSkill.volunteer_id == VolunteerProfile.account_id,
            Skill.code == skill_code,
            Skill.is_active.is_(True),
            or_(Skill.qualification_type.is_(None), qualification_matches),
        )
        .exists()
    )


def _bounding_box_conditions(lat_col, lng_col, lat: float, lng: float, radius_km: float) -> list:
    """SQL predicates restricting rows to a conservative lat/lng rectangle."""
    min_lat, max_lat, min_lng, max_lng = bounding_box(lat, lng, radius_km)
    clauses = [lat_col.between(min_lat, max_lat)]
    if min_lng <= max_lng:
        clauses.append(lng_col.between(min_lng, max_lng))
    else:  # antimeridian wrap
        clauses.append(or_(lng_col >= min_lng, lng_col <= max_lng))
    return clauses


def required_age_for(category: HelpCategory | None) -> int:
    """Minimum age, with minors restricted to low-priority, low-risk, non-emergency work."""
    if category is None:
        return 18
    required = int(category.min_volunteer_age or 18)
    minor_permitted = (
        category.allow_minor
        and category.priority_tier == PriorityTier.LOW
        and category.risk_level == RiskLevel.LOW
        and not category.is_emergency
    )
    if not minor_permitted:
        required = max(required, 18)
    return required


def _rating_stats(db: Session, volunteer_ids: list[uuid.UUID]) -> dict[uuid.UUID, tuple[float, int]]:
    if not volunteer_ids:
        return {}
    rows = db.execute(
        select(
            Assignment.volunteer_id,
            func.avg(TaskFeedback.rating),
            func.count(TaskFeedback.id),
        )
        .join(TaskFeedback, TaskFeedback.assignment_id == Assignment.id)
        .where(Assignment.volunteer_id.in_(volunteer_ids))
        .group_by(Assignment.volunteer_id)
    ).all()
    return {row[0]: (float(row[1]), int(row[2])) for row in rows}


def _active_task_counts(db: Session, volunteer_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not volunteer_ids:
        return {}
    rows = db.execute(
        select(Assignment.volunteer_id, func.count(Assignment.id))
        .where(
            Assignment.volunteer_id.in_(volunteer_ids),
            Assignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES),
        )
        .group_by(Assignment.volunteer_id)
    ).all()
    return {row[0]: int(row[1]) for row in rows}


def _load_profiles(db: Session, conditions: list, limit: int) -> list[VolunteerProfile]:
    stmt = (
        select(VolunteerProfile)
        .join(Account, Account.id == VolunteerProfile.account_id)
        .options(
            joinedload(VolunteerProfile.account),
            selectinload(VolunteerProfile.skills).joinedload(VolunteerSkill.skill),
            selectinload(VolunteerProfile.qualifications),
            selectinload(VolunteerProfile.preferred_categories),
        )
        .where(*conditions)
        .limit(limit)
    )
    return list(db.scalars(stmt).unique().all())


# ── Stage 1: hard eligibility filtering (matching engine) ───────
def find_eligible_candidates(
    db: Session,
    *,
    category: HelpCategory,
    subcategory: str | None,
    lat: float,
    lng: float,
    radius_km: float,
    now: datetime | None = None,
    max_results: int = 300,
) -> list[Candidate]:
    now = now or utcnow()
    settings = get_settings()
    requirements = get_requirements(category, subcategory)
    fresh_cutoff = now - timedelta(hours=settings.LOCATION_FRESHNESS_HOURS)
    max_active = int(_setting_int(db, "max_active_tasks_per_volunteer", 3))

    conditions: list = [
        Account.role == AccountRole.VOLUNTEER,
        Account.status == AccountStatus.ACTIVE,
        VolunteerProfile.is_available.is_(True),
        VolunteerProfile.current_lat.is_not(None),
        VolunteerProfile.current_lng.is_not(None),
        VolunteerProfile.location_updated_at.is_not(None),
        VolunteerProfile.location_updated_at >= fresh_cutoff,
        _approved_verification_exists(now),
    ]

    # Age gate (minors only for permitted low-risk categories).
    required_age = required_age_for(category)
    conditions.append(VolunteerProfile.date_of_birth.is_not(None))
    conditions.append(VolunteerProfile.date_of_birth <= years_before(now.date(), required_age))

    # Required skills (self-declared open skills; regulated skills need verified qualification).
    for code in requirements.required_skills:
        conditions.append(_skill_exists(code, now))
    # All-of qualifications.
    for qualification_type in requirements.required_qualifications:
        conditions.append(_qualification_exists(qualification_type, now))
    # Any-of qualifications.
    if requirements.any_qualifications:
        conditions.append(
            or_(*[_qualification_exists(q, now) for q in requirements.any_qualifications])
        )

    conditions.extend(
        _bounding_box_conditions(
            VolunteerProfile.current_lat, VolunteerProfile.current_lng, lat, lng, radius_km
        )
    )

    profiles = _load_profiles(db, conditions, limit=max_results)
    ids = [p.account_id for p in profiles]
    active_counts = _active_task_counts(db, ids)
    ratings = _rating_stats(db, ids)

    candidates: list[Candidate] = []
    for profile in profiles:
        active_tasks = active_counts.get(profile.account_id, 0)
        if active_tasks >= max_active:
            continue
        if profile.current_lat is None or profile.current_lng is None:
            continue
        distance = haversine_km(lat, lng, profile.current_lat, profile.current_lng)
        effective_radius = min(float(profile.service_radius_km), radius_km)
        if distance > effective_radius + 1e-6:
            continue
        avg_rating, rating_count = ratings.get(profile.account_id, (None, 0))
        candidates.append(
            Candidate(
                profile=profile,
                account=profile.account,
                distance_km=distance,
                active_tasks=active_tasks,
                avg_rating=avg_rating,
                rating_count=rating_count,
            )
        )
    return candidates


def _setting_int(db: Session, key: str, default: int) -> int:
    from app.services.settings import get_setting

    try:
        return int(get_setting(db, key))
    except Exception:  # pragma: no cover
        return default


# ── SOS candidates (adult, opted-in, available, approved) ──────
def find_sos_candidates(
    db: Session,
    *,
    lat: float,
    lng: float,
    radius_km: float,
    now: datetime | None = None,
    max_results: int = 300,
) -> list[Candidate]:
    now = now or utcnow()
    settings = get_settings()
    fresh_cutoff = now - timedelta(hours=settings.LOCATION_FRESHNESS_HOURS)
    conditions: list = [
        Account.role == AccountRole.VOLUNTEER,
        Account.status == AccountStatus.ACTIVE,
        VolunteerProfile.is_available.is_(True),
        VolunteerProfile.sos_opt_in.is_(True),
        VolunteerProfile.current_lat.is_not(None),
        VolunteerProfile.current_lng.is_not(None),
        VolunteerProfile.location_updated_at.is_not(None),
        VolunteerProfile.location_updated_at >= fresh_cutoff,
        _approved_verification_exists(now),
        # Hard adult-only rule: minors never receive emergency alerts.
        VolunteerProfile.date_of_birth.is_not(None),
        VolunteerProfile.date_of_birth <= years_before(now.date(), 18),
    ]
    conditions.extend(
        _bounding_box_conditions(
            VolunteerProfile.current_lat, VolunteerProfile.current_lng, lat, lng, radius_km
        )
    )

    profiles = _load_profiles(db, conditions, limit=max_results)
    ids = [p.account_id for p in profiles]
    active_counts = _active_task_counts(db, ids)
    ratings = _rating_stats(db, ids)
    candidates: list[Candidate] = []
    for profile in profiles:
        if profile.current_lat is None or profile.current_lng is None:
            continue
        distance = haversine_km(lat, lng, profile.current_lat, profile.current_lng)
        effective_radius = min(float(profile.service_radius_km), radius_km)
        if distance > effective_radius + 1e-6:
            continue
        avg_rating, rating_count = ratings.get(profile.account_id, (None, 0))
        candidates.append(
            Candidate(
                profile=profile,
                account=profile.account,
                distance_km=distance,
                active_tasks=active_counts.get(profile.account_id, 0),
                avg_rating=avg_rating,
                rating_count=rating_count,
            )
        )
    return candidates


# ── Nearby open requests for the volunteer feed ─────────────────
def find_open_requests_near(
    db: Session,
    *,
    lat: float,
    lng: float,
    radius_km: float,
    now: datetime | None = None,
    limit: int = 500,
) -> list[HelpRequest]:
    now = now or utcnow()
    conditions: list = [
        HelpRequest.status.in_([RequestStatus.OPEN, RequestStatus.OFFERS_RECEIVED]),
        HelpRequest.category_id.is_not(None),
        or_(HelpRequest.expires_at.is_(None), HelpRequest.expires_at > now),
    ]
    conditions.extend(
        _bounding_box_conditions(
            RequestLocation.latitude, RequestLocation.longitude, lat, lng, radius_km
        )
    )
    stmt = (
        select(HelpRequest)
        .join(RequestLocation, RequestLocation.request_id == HelpRequest.id)
        .where(*conditions)
        .order_by(HelpRequest.submitted_at.desc(), HelpRequest.id.desc())
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


def offers_by_volunteer_for_requests(
    db: Session, volunteer_id: uuid.UUID, request_ids: list[uuid.UUID]
) -> dict[uuid.UUID, RequestOffer]:
    if not request_ids:
        return {}
    rows = db.scalars(
        select(RequestOffer).where(
            RequestOffer.volunteer_id == volunteer_id, RequestOffer.request_id.in_(request_ids)
        )
    ).all()
    return {offer.request_id: offer for offer in rows}


def active_offer_count(db: Session, request_id: uuid.UUID) -> int:
    total = db.scalar(
        select(func.count(RequestOffer.id)).where(
            RequestOffer.request_id == request_id,
            RequestOffer.status.in_([OfferStatus.PENDING, OfferStatus.SELECTED]),
        )
    )
    return int(total or 0)
