"""Shared task-completion finalisation (citizen confirmation and dispute outcomes)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.errors import ConflictError
from app.core.time import ensure_utc, utcnow
from app.models.enums import AssignmentStatus, RequestStatus
from app.models.requests import Assignment, HelpRequest
from app.models.volunteer import VolunteerProfile
from app.services.events import add_request_event
from app.services.notifications import create_notification, enqueue_outbox
from app.services.points import (
    award_completion_points,
    evaluate_badges,
    points_disabled_for_request,
)


def finalize_assignment_completion(
    db: Session,
    request: HelpRequest,
    assignment: Assignment,
    *,
    actor_id: uuid.UUID | None = None,
    source: str = "citizen_confirmed",
    now: datetime | None = None,
) -> dict:
    """Mark a task completed, bump experience, award points + badges, notify both parties.

    Idempotent only at the ledger level (``award:<assignment.id>`` reference); the
    assignment state machine prevents calling this twice from the API.
    """
    if assignment.status == AssignmentStatus.COMPLETED:
        raise ConflictError("This task has already been completed.", code="ALREADY_COMPLETED")

    now = now or utcnow()
    assignment.status = AssignmentStatus.COMPLETED
    assignment.completed_at = now
    if assignment.finished_at is None:
        assignment.finished_at = now
    started = assignment.started_at or assignment.assigned_at
    if started is not None:
        assignment.duration_minutes = max(
            0, int((ensure_utc(now) - ensure_utc(started)).total_seconds() // 60)
        )

    request.status = RequestStatus.COMPLETED
    request.completed_at = now
    db.flush()

    profile = db.get(VolunteerProfile, assignment.volunteer_id)
    if profile is not None:
        profile.completed_tasks_count = int(profile.completed_tasks_count or 0) + 1
        db.flush()

    award = award_completion_points(db, assignment, request)
    # Emergency responses are never gamified: no points and no achievement badges.
    if profile is not None and not points_disabled_for_request(db, request):
        badges = evaluate_badges(db, profile)
    else:
        badges = []

    add_request_event(
        db,
        request,
        "assignment.completed",
        actor_id=actor_id,
        payload={
            "assignment_id": str(assignment.id),
            "source": source,
            "points_awarded": award.points if award is not None else 0,
        },
    )

    points_text = (
        f" You earned +{award.points} points." if award is not None else ""
    )
    create_notification(
        db,
        assignment.volunteer_id,
        "task.completion_confirmed",
        "Task completion confirmed",
        f"Your task \"{request.title[:80]}\" was confirmed as completed.{points_text}",
        data={
            "assignment_id": str(assignment.id),
            "request_id": str(request.id),
            "points_awarded": award.points if award is not None else 0,
        },
    )
    if source != "citizen_confirmed" or actor_id != request.citizen_id:
        create_notification(
            db,
            request.citizen_id,
            "request.completed",
            "Request marked completed",
            f"Your request \"{request.title[:80]}\" is now marked as completed.",
            data={"request_id": str(request.id), "assignment_id": str(assignment.id)},
        )
    enqueue_outbox(
        db,
        "realtime.event",
        {
            "account_ids": [str(request.citizen_id), str(assignment.volunteer_id)],
            "event": "task.completed",
            "data": {"request_id": str(request.id), "assignment_id": str(assignment.id)},
        },
    )
    return {
        "award": award,
        "badges": badges,
        "duration_minutes": assignment.duration_minutes,
    }
