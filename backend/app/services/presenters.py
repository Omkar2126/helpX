"""Serialization helpers that combine ORM rows with privacy rules and derived fields.

Kept outside the API layer so services (e.g. task views) can reuse the exact same
request/privacy presentation as the request endpoints.
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.enums import OfferStatus
from app.models.requests import AIClassification, HelpRequest, RequestOffer
from app.schemas.ai import ClassificationRead
from app.schemas.common import ApproxLocationRead, ExactLocationRead
from app.schemas.request import RequestDetailRead, RequestRead
from app.schemas.taxonomy import CategoryRead


def approx_location(loc) -> ApproxLocationRead | None:
    if loc is None:
        return None
    return ApproxLocationRead(
        public_latitude=loc.public_latitude,
        public_longitude=loc.public_longitude,
        area_label=loc.area_label,
        city=loc.city,
        state=loc.state,
    )


def exact_location(loc) -> ExactLocationRead | None:
    if loc is None:
        return None
    return ExactLocationRead(
        public_latitude=loc.public_latitude,
        public_longitude=loc.public_longitude,
        area_label=loc.area_label,
        city=loc.city,
        state=loc.state,
        latitude=loc.latitude,
        longitude=loc.longitude,
        address_line=loc.address_line,
        landmark=loc.landmark,
    )


def active_offer_count(db: Session, request_id) -> int:
    total = db.scalar(
        select(func.count(RequestOffer.id)).where(
            RequestOffer.request_id == request_id,
            RequestOffer.status.in_([OfferStatus.PENDING, OfferStatus.SELECTED]),
        )
    )
    return int(total or 0)


def request_read(db: Session, request: HelpRequest, *, exact: bool = False) -> RequestRead:
    """Serialize a request. Coarse location unless ``exact`` is explicitly requested."""
    from app.services.requests import emergency_guidance

    location = exact_location(request.location) if exact else approx_location(request.location)
    emergency_guidance_text = None
    if request.category is not None and request.category.is_emergency:
        emergency_guidance_text = emergency_guidance(db)

    ai_classification = None
    classification = db.scalar(
        select(AIClassification)
        .where(AIClassification.request_id == request.id)
        .order_by(AIClassification.created_at.desc())
    )
    if classification is not None:
        ai_classification = ClassificationRead.model_validate(classification)

    return RequestRead(
        id=request.id,
        citizen_id=request.citizen_id,
        title=request.title,
        description=request.description,
        category=CategoryRead.model_validate(request.category) if request.category is not None else None,
        subcategory=request.subcategory,
        priority_tier=request.priority_tier,
        urgency=request.urgency,
        status=request.status,
        when_needed=request.when_needed,
        scheduled_for=request.scheduled_for,
        additional_instructions=request.additional_instructions,
        public_area_label=request.public_area_label,
        expires_at=request.expires_at,
        submitted_at=request.submitted_at,
        completed_at=request.completed_at,
        canceled_at=request.canceled_at,
        cancel_reason=request.cancel_reason,
        created_at=request.created_at,
        updated_at=request.updated_at,
        offer_count=active_offer_count(db, request.id),
        location=location,
        ai_classification=ai_classification,
        emergency_guidance=emergency_guidance_text,
    )


def request_detail_read(db: Session, request: HelpRequest) -> RequestDetailRead:
    """Owner/admin view: exact location for the requesting citizen while active."""
    from app.services import requests as request_service
    from app.services.assignments import volunteer_public

    base = request_read(db, request, exact=True)
    active = request_service.active_assignment_for(db, request.id)
    volunteer = volunteer_public(db, active.volunteer_id) if active is not None else None
    return RequestDetailRead(
        **base.model_dump(),
        active_assignment_id=active.id if active is not None else None,
        active_volunteer=volunteer,
    )
