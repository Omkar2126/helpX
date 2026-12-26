"""Two-stage matching engine.

Stage 1 (repositories.matching): SQL hard-eligibility filtering (availability,
fresh location, approved verification, age/minor rules, required skills,
verified qualifications, workload cap, radius).
Stage 2 (this module): deterministic ranking on distance, skill fit,
experience, citizen rating and remaining availability. Distance can never
override a hard requirement because ineligible volunteers never reach ranking.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.core.time import age_years, utcnow
from app.models.enums import (
    PRIORITY_ORDER,
    AssignmentStatus,
    PriorityTier,
    QualificationStatus,
    RiskLevel,
    SosStatus,
    VerificationStatus,
)
from app.models.requests import Assignment, HelpRequest
from app.models.taxonomy import HelpCategory
from app.models.volunteer import VolunteerProfile
from app.repositories import matching as matching_repo
from app.repositories.matching import Candidate, required_age_for
from app.seed_data import SOS_QUALIFICATION_TYPES
from app.services.accounts import is_minor_profile, volunteer_age
from app.services.geo import haversine_km
from app.services.requirements import EligibilityRequirements, get_requirements
from app.services.settings import get_setting


@dataclass
class EligibilityCheck:
    eligible: bool
    reasons: list[str] = field(default_factory=list)
    requirements: EligibilityRequirements = field(default_factory=EligibilityRequirements)


@dataclass
class RankedVolunteer:
    account_id: uuid.UUID
    profile: VolunteerProfile
    account: Any
    distance_km: float
    score: float
    breakdown: dict[str, float]
    active_tasks: int
    avg_rating: float | None
    rating_count: int


# ── Effective skills & qualifications ───────────────────────────
def effective_qualifications(profile: VolunteerProfile, now: datetime | None = None) -> set[str]:
    now = now or utcnow()
    result: set[str] = set()
    for qualification in profile.qualifications:
        if qualification.status != QualificationStatus.APPROVED:
            continue
        if qualification.expires_at is not None and qualification.expires_at <= now:
            continue
        result.add(qualification.qualification_type)
    return result


def effective_skills(profile: VolunteerProfile, qualifications: set[str]) -> set[str]:
    """Skills a volunteer can actually exercise: open skills, or regulated ones with a valid qualification."""
    result: set[str] = set()
    for link in profile.skills:
        skill = link.skill
        if skill is None or not skill.is_active:
            continue
        if skill.qualification_type is None or skill.qualification_type in qualifications:
            result.add(skill.code)
    return result


# ── Per-volunteer eligibility (used by feed detail, offer re-check, ranking) ──
def check_volunteer_eligibility(
    *,
    profile: VolunteerProfile,
    qualifications: set[str],
    skills: set[str],
    category: HelpCategory | None,
    subcategory: str | None,
    now: datetime | None = None,
    active_tasks: int | None = None,
    max_active: int | None = None,
    distance_km: float | None = None,
    radius_km: float | None = None,
    check_availability: bool = True,
) -> EligibilityCheck:
    now = now or utcnow()
    reasons: list[str] = []

    if category is None or not category.is_active:
        return EligibilityCheck(eligible=False, reasons=["category_unavailable"])

    if check_availability and not profile.is_available:
        reasons.append("profile_unavailable")

    today = now.date()
    age = age_years(profile.date_of_birth, today)
    if age is None:
        reasons.append("date_of_birth_missing")
    else:
        required_age = required_age_for(category)
        minor_permitted = (
            required_age < 18
            and category.allow_minor
            and category.priority_tier == PriorityTier.LOW
            and category.risk_level == RiskLevel.LOW
            and not category.is_emergency
        )
        if age < 16:
            reasons.append("below_minimum_age")
        elif age < 18:
            if not minor_permitted or age < required_age or profile.volunteer_type.value != "student":
                reasons.append("minor_not_permitted")
            elif not (profile.guardian_consent and profile.guardian_contact and profile.institution_id):
                reasons.append("guardian_consent_required")
        elif age < required_age:
            reasons.append("below_minimum_age")

    requirements = get_requirements(category, subcategory)
    for skill_code in requirements.required_skills:
        if skill_code not in skills:
            reasons.append(f"missing_skill:{skill_code}")
    for qualification_type in requirements.required_qualifications:
        if qualification_type not in qualifications:
            reasons.append(f"missing_qualification:{qualification_type}")
    if requirements.any_qualifications and not (set(requirements.any_qualifications) & qualifications):
        reasons.append("missing_any_qualification:" + "|".join(requirements.any_qualifications))

    if active_tasks is not None and max_active is not None and active_tasks >= max_active:
        reasons.append("workload_cap_reached")

    if distance_km is not None and radius_km is not None:
        effective_radius = min(float(profile.service_radius_km), float(radius_km))
        if distance_km > effective_radius + 1e-6:
            reasons.append("outside_service_radius")

    return EligibilityCheck(eligible=not reasons, reasons=reasons, requirements=requirements)


# ── Stage 2 scoring ─────────────────────────────────────────────
def load_weights(db: Session) -> dict[str, float]:
    return {
        "distance": float(get_setting(db, "weight_distance")),
        "skills": float(get_setting(db, "weight_skills")),
        "experience": float(get_setting(db, "weight_experience")),
        "rating": float(get_setting(db, "weight_rating")),
        "availability": float(get_setting(db, "weight_availability")),
    }


def score_candidate(
    *,
    distance_km: float,
    service_radius_km: float,
    radius_km: float,
    completed_tasks: int,
    avg_rating: float | None,
    rating_count: int,
    active_tasks: int,
    max_active: int,
    category_id: uuid.UUID,
    preferred_category_ids: set[uuid.UUID],
    skills: set[str],
    requirements: EligibilityRequirements,
    weights: dict[str, float],
) -> tuple[float, dict[str, float]]:
    effective_radius = max(0.001, min(float(service_radius_km), float(radius_km)))
    proximity = max(0.0, min(1.0, 1.0 - (distance_km / effective_radius)))

    required = set(requirements.required_skills)
    if required:
        matched = len(required & skills) / len(required)
        skill_fit = 0.7 + 0.3 * matched
    else:
        skill_fit = 0.9 if category_id in preferred_category_ids else 0.6
    if category_id in preferred_category_ids:
        skill_fit = min(1.0, skill_fit + 0.05)

    experience = min(1.0, max(0, completed_tasks) / 20.0)
    rating = (avg_rating / 5.0) if (rating_count > 0 and avg_rating is not None) else 0.7
    availability = max(0.0, min(1.0, 1.0 - active_tasks / max(1, max_active)))

    total_weight = sum(max(0.0, value) for value in weights.values()) or 1.0
    total = (
        weights.get("distance", 0.0) * proximity
        + weights.get("skills", 0.0) * skill_fit
        + weights.get("experience", 0.0) * experience
        + weights.get("rating", 0.0) * rating
        + weights.get("availability", 0.0) * availability
    ) / total_weight * 100.0

    breakdown = {
        "distance": round(proximity, 4),
        "skills": round(skill_fit, 4),
        "experience": round(experience, 4),
        "rating": round(rating, 4),
        "availability": round(availability, 4),
    }
    return round(total, 2), breakdown


# ── Public API ──────────────────────────────────────────────────
def find_ranked_volunteers(
    db: Session,
    request: HelpRequest,
    *,
    radius_km: float | None = None,
    limit: int | None = None,
    now: datetime | None = None,
) -> list[RankedVolunteer]:
    now = now or utcnow()
    category = request.category
    location = request.location
    if category is None or location is None or not category.is_active:
        return []

    configured_radius = float(get_setting(db, "matching_radius_km"))
    max_radius = float(get_setting(db, "max_matching_radius_km"))
    radius = min(float(radius_km or configured_radius), max_radius)
    if radius <= 0:
        return []
    max_active = int(get_setting(db, "max_active_tasks_per_volunteer"))

    candidates: list[Candidate] = matching_repo.find_eligible_candidates(
        db,
        category=category,
        subcategory=request.subcategory,
        lat=location.latitude,
        lng=location.longitude,
        radius_km=radius,
        now=now,
    )
    weights = load_weights(db)
    ranked: list[RankedVolunteer] = []
    for candidate in candidates:
        profile = candidate.profile
        qualifications = effective_qualifications(profile, now)
        skills = effective_skills(profile, qualifications)
        check = check_volunteer_eligibility(
            profile=profile,
            qualifications=qualifications,
            skills=skills,
            category=category,
            subcategory=request.subcategory,
            now=now,
            active_tasks=candidate.active_tasks,
            max_active=max_active,
            distance_km=candidate.distance_km,
            radius_km=radius,
        )
        if not check.eligible:
            continue
        preferred_ids = {link.category_id for link in profile.preferred_categories}
        score, breakdown = score_candidate(
            distance_km=candidate.distance_km,
            service_radius_km=profile.service_radius_km,
            radius_km=radius,
            completed_tasks=profile.completed_tasks_count,
            avg_rating=candidate.avg_rating,
            rating_count=candidate.rating_count,
            active_tasks=candidate.active_tasks,
            max_active=max_active,
            category_id=category.id,
            preferred_category_ids=preferred_ids,
            skills=skills,
            requirements=check.requirements,
            weights=weights,
        )
        ranked.append(
            RankedVolunteer(
                account_id=profile.account_id,
                profile=profile,
                account=candidate.account,
                distance_km=round(candidate.distance_km, 3),
                score=score,
                breakdown=breakdown,
                active_tasks=candidate.active_tasks,
                avg_rating=candidate.avg_rating,
                rating_count=candidate.rating_count,
            )
        )

    ranked.sort(key=lambda item: (-item.score, item.distance_km, str(item.account_id)))
    if limit is not None:
        ranked = ranked[: max(0, limit)]
    return ranked


def find_sos_recipients(
    db: Session,
    *,
    latitude: float,
    longitude: float,
    radius_km: float | None = None,
    limit: int | None = None,
    now: datetime | None = None,
) -> list[RankedVolunteer]:
    """Experienced, opted-in, available ADULT volunteers near an SOS event."""
    now = now or utcnow()
    configured_radius = float(get_setting(db, "sos_radius_km"))
    radius = float(radius_km or configured_radius)
    max_recipients = int(limit or get_setting(db, "sos_max_recipients"))
    min_tasks = int(get_setting(db, "sos_min_completed_tasks"))
    min_rating = float(get_setting(db, "sos_min_volunteer_rating"))

    candidates = matching_repo.find_sos_candidates(
        db, lat=latitude, lng=longitude, radius_km=radius, now=now
    )
    ranked: list[RankedVolunteer] = []
    for candidate in candidates:
        profile = candidate.profile
        # Hard adult-only defense in depth (repository already filters).
        age = volunteer_age(profile, now.date())
        if age is None or age < 18 or is_minor_profile(profile, now.date()):
            continue
        qualifications = effective_qualifications(profile, now)
        experienced = profile.completed_tasks_count >= min_tasks or bool(
            qualifications & set(SOS_QUALIFICATION_TYPES)
        )
        if not experienced:
            continue
        if min_rating > 0 and candidate.rating_count > 0 and candidate.avg_rating is not None:
            if candidate.avg_rating < min_rating:
                continue
        effective_radius = max(0.001, min(float(profile.service_radius_km), radius))
        proximity = max(0.0, min(1.0, 1.0 - candidate.distance_km / effective_radius))
        experience = min(1.0, profile.completed_tasks_count / 20.0)
        rating = (candidate.avg_rating / 5.0) if candidate.rating_count and candidate.avg_rating else 0.7
        score = round((0.55 * proximity + 0.25 * experience + 0.20 * rating) * 100.0, 2)
        ranked.append(
            RankedVolunteer(
                account_id=profile.account_id,
                profile=profile,
                account=candidate.account,
                distance_km=round(candidate.distance_km, 3),
                score=score,
                breakdown={
                    "distance": round(proximity, 4),
                    "experience": round(experience, 4),
                    "rating": round(rating, 4),
                },
                active_tasks=candidate.active_tasks,
                avg_rating=candidate.avg_rating,
                rating_count=candidate.rating_count,
            )
        )
    ranked.sort(key=lambda item: (-item.score, item.distance_km, str(item.account_id)))
    return ranked[:max_recipients]


# ── Volunteer-side helpers ──────────────────────────────────────
def active_task_count(db: Session, volunteer_id: uuid.UUID) -> int:
    from sqlalchemy import func, select

    return int(
        db.scalar(
            select(func.count(Assignment.id)).where(
                Assignment.volunteer_id == volunteer_id,
                Assignment.status.in_(
                    [
                        AssignmentStatus.ASSIGNED,
                        AssignmentStatus.IN_PROGRESS,
                        AssignmentStatus.AWAITING_CONFIRMATION,
                        AssignmentStatus.DISPUTED,
                    ]
                ),
            )
        )
        or 0
    )


def evaluate_request_for_volunteer(
    db: Session, request: HelpRequest, profile: VolunteerProfile, now: datetime | None = None
) -> EligibilityCheck:
    """Eligibility of a specific volunteer for a specific request (used by feed + offer re-check)."""
    now = now or utcnow()
    qualifications = effective_qualifications(profile, now)
    skills = effective_skills(profile, qualifications)
    distance_km = None
    if (
        request.location is not None
        and profile.current_lat is not None
        and profile.current_lng is not None
    ):
        distance_km = haversine_km(
            request.location.latitude,
            request.location.longitude,
            profile.current_lat,
            profile.current_lng,
        )
    max_active = int(get_setting(db, "max_active_tasks_per_volunteer"))
    radius = float(get_setting(db, "matching_radius_km"))
    return check_volunteer_eligibility(
        profile=profile,
        qualifications=qualifications,
        skills=skills,
        category=request.category,
        subcategory=request.subcategory,
        now=now,
        active_tasks=active_task_count(db, profile.account_id),
        max_active=max_active,
        distance_km=distance_km,
        radius_km=radius,
    )


def require_available_volunteer(profile: VolunteerProfile) -> None:
    if profile.current_lat is None or profile.current_lng is None or profile.location_updated_at is None:
        raise ConflictError(
            "Set your current approximate location before browsing nearby requests.",
            code="LOCATION_REQUIRED",
        )
    if not profile.is_available:
        raise ConflictError(
            "Set yourself available before browsing or accepting nearby requests.",
            code="VOLUNTEER_NOT_AVAILABLE",
        )
