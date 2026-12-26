"""Append-only volunteer points ledger, badge evaluation, anti-fraud and leaderboard.

Formula (all weights runtime-configurable through platform_settings):

    award   = min(task_cap, base + duration_points + difficulty_points)
    bonus   = feedback_bonus (5★ or 4★, never on safety-flagged feedback)
    balance = SUM(point_transactions.points)

Points are only minted after the citizen confirms completion (or an admin
resolves a dispute in the volunteer's favour). Emergency work is never rewarded.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.core.time import ensure_utc, utcnow
from app.models.account import Account
from app.models.volunteer import VolunteerProfile
from app.models.enums import (
    AccountRole,
    AccountStatus,
    PointTxnType,
    VerificationStatus,
    VolunteerType,
)
from app.models.requests import Assignment, HelpRequest, TaskFeedback
from app.models.rewards import (
    AchievementBadge,
    PointTransaction,
    VolunteerAchievement,
)
from app.models.verification import IdentityVerification
from app.services.notifications import create_notification
from app.services.settings import get_setting


def get_balance(db: Session, volunteer_id: uuid.UUID) -> int:
    total = db.scalar(
        select(func.coalesce(func.sum(PointTransaction.points), 0)).where(
            PointTransaction.volunteer_id == volunteer_id
        )
    )
    return int(total or 0)


def get_lifetime_earned(db: Session, volunteer_id: uuid.UUID) -> int:
    total = db.scalar(
        select(func.coalesce(func.sum(PointTransaction.points), 0)).where(
            PointTransaction.volunteer_id == volunteer_id,
            PointTransaction.points > 0,
        )
    )
    return int(total or 0)


def _existing_reference(db: Session, reference: str) -> PointTransaction | None:
    return db.scalar(select(PointTransaction).where(PointTransaction.reference == reference))


def points_disabled_for_request(db: Session, request: HelpRequest) -> bool:
    if not get_setting(db, "points_disabled_for_emergency"):
        return False
    if request.category is not None and request.category.is_emergency:
        return True
    # High priority tier is reserved for medical emergencies by the taxonomy.
    from app.models.enums import PriorityTier

    return request.priority_tier == PriorityTier.HIGH


def calculate_completion_points(db: Session, assignment: Assignment, request: HelpRequest) -> dict[str, int]:
    """Pure calculation returning the breakdown (no side effects)."""
    finished = assignment.finished_at or assignment.completed_at or utcnow()
    started = assignment.started_at or assignment.assigned_at
    duration_minutes = max(0, int((ensure_utc(finished) - ensure_utc(started)).total_seconds() // 60))

    cap_minutes = int(get_setting(db, "points_duration_cap_minutes"))
    base = int(get_setting(db, "points_base"))
    per_10 = int(get_setting(db, "points_per_10_minutes"))
    duration_points = (min(duration_minutes, cap_minutes) // 10) * per_10

    difficulty = getattr(request.category, "points_difficulty", 1) if request.category else 1
    if difficulty >= 3:
        difficulty_points = int(get_setting(db, "points_difficulty_high"))
    elif difficulty == 2:
        difficulty_points = int(get_setting(db, "points_difficulty_medium"))
    else:
        difficulty_points = 0

    cap = int(get_setting(db, "points_task_cap"))
    total = min(cap, max(0, base + duration_points + difficulty_points))
    return {
        "base": base,
        "duration_minutes": duration_minutes,
        "duration_points": duration_points,
        "difficulty": difficulty,
        "difficulty_points": difficulty_points,
        "total": total,
    }


def award_completion_points(
    db: Session, assignment: Assignment, request: HelpRequest
) -> PointTransaction | None:
    reference = f"award:{assignment.id}"
    existing = _existing_reference(db, reference)
    if existing is not None:
        return existing
    if assignment.status.value != "completed":
        raise ConflictError("Points can only be awarded for a completed assignment.", code="ASSIGNMENT_NOT_COMPLETED")
    if points_disabled_for_request(db, request):
        return None

    breakdown = calculate_completion_points(db, assignment, request)
    if breakdown["total"] <= 0:
        return None

    txn = PointTransaction(
        volunteer_id=assignment.volunteer_id,
        assignment_id=assignment.id,
        txn_type=PointTxnType.AWARD,
        points=breakdown["total"],
        reason=f"Task completed: {request.title[:180]}",
        reference=reference,
    )
    db.add(txn)
    db.flush()

    create_notification(
        db,
        assignment.volunteer_id,
        "points.awarded",
        "You earned points",
        f"+{breakdown['total']} points for completing \"{request.title[:80]}\".",
        data={"assignment_id": str(assignment.id), "request_id": str(request.id), "points": breakdown["total"]},
    )
    return txn


def award_feedback_bonus(
    db: Session, assignment: Assignment, request: HelpRequest, feedback: TaskFeedback
) -> PointTransaction | None:
    reference = f"feedback_bonus:{assignment.id}"
    existing = _existing_reference(db, reference)
    if existing is not None:
        return existing
    if feedback.safety_issue_flag or feedback.rating < 4:
        return None
    if points_disabled_for_request(db, request):
        return None

    bonus = int(
        get_setting(db, "points_feedback_bonus_5")
        if feedback.rating == 5
        else get_setting(db, "points_feedback_bonus_4")
    )
    if bonus <= 0:
        return None

    txn = PointTransaction(
        volunteer_id=assignment.volunteer_id,
        assignment_id=assignment.id,
        txn_type=PointTxnType.FEEDBACK_BONUS,
        points=bonus,
        reason=f"Positive feedback ({feedback.rating}/5) for: {request.title[:150]}",
        reference=reference,
    )
    db.add(txn)
    db.flush()
    create_notification(
        db,
        assignment.volunteer_id,
        "points.awarded",
        "Feedback bonus added",
        f"+{bonus} bonus points for a {feedback.rating}-star experience.",
        data={"assignment_id": str(assignment.id), "points": bonus},
    )
    return txn


def evaluate_badges(db: Session, profile: VolunteerProfile) -> list[AchievementBadge]:
    """Award any newly earned badges (idempotent via unique constraint + pre-check)."""
    badges = db.scalars(select(AchievementBadge).where(AchievementBadge.is_active.is_(True))).all()
    owned = set(
        db.scalars(
            select(VolunteerAchievement.badge_id).where(
                VolunteerAchievement.volunteer_id == profile.account_id
            )
        ).all()
    )
    newly: list[AchievementBadge] = []
    for badge in badges:
        if badge.id in owned:
            continue
        criteria = badge.criteria or {}
        required_tasks = int(criteria.get("completed_tasks", 0))
        if required_tasks <= 0:
            continue
        if profile.completed_tasks_count >= required_tasks:
            db.add(VolunteerAchievement(volunteer_id=profile.account_id, badge_id=badge.id))
            newly.append(badge)
            create_notification(
                db,
                profile.account_id,
                "badge.earned",
                "New achievement unlocked",
                f"You earned the \"{badge.name}\" badge.",
                data={"badge_code": badge.code, "badge_id": str(badge.id)},
            )
    if newly:
        db.flush()
    return newly


def list_transactions(
    db: Session, volunteer_id: uuid.UUID, page: int = 1, page_size: int = 20
) -> tuple[list[PointTransaction], int]:
    base = select(PointTransaction).where(PointTransaction.volunteer_id == volunteer_id)
    total = int(db.scalar(select(func.count()).select_from(base.subquery())) or 0)
    items = list(
        db.scalars(
            base.order_by(PointTransaction.created_at.desc(), PointTransaction.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return items, total


def adjust_points(
    db: Session, admin: Account, volunteer_id: uuid.UUID, points: int, reason: str
) -> PointTransaction:
    if points == 0:
        raise BadRequestError("Adjustment must be non-zero.", code="INVALID_POINTS")
    if abs(points) > 10_000:
        raise BadRequestError("Adjustment magnitude is too large.", code="INVALID_POINTS")
    if not reason or len(reason.strip()) < 3:
        raise BadRequestError("A reason is required for point adjustments.", code="REASON_REQUIRED")
    account = db.get(Account, volunteer_id)
    if account is None or account.role != AccountRole.VOLUNTEER:
        raise NotFoundError("Volunteer not found.", code="VOLUNTEER_NOT_FOUND")
    if points < 0:
        balance = get_balance(db, volunteer_id)
        if balance + points < 0:
            raise ConflictError(
                f"Adjustment would make the balance negative (current balance {balance}).",
                code="INSUFFICIENT_POINTS",
            )
    txn = PointTransaction(
        volunteer_id=volunteer_id,
        txn_type=PointTxnType.ADJUSTMENT,
        points=points,
        reason=reason.strip()[:280],
        reference=f"adjust:{uuid.uuid4().hex}",
        created_by_id=admin.id,
    )
    db.add(txn)
    db.flush()
    create_notification(
        db,
        volunteer_id,
        "points.adjusted",
        "Points adjusted by support",
        f"An administrator adjusted your points by {points:+d}. Reason: {reason.strip()[:200]}",
        data={"points": points, "transaction_id": str(txn.id)},
    )
    return txn


def reverse_assignment_points(
    db: Session, admin: Account, assignment_id: uuid.UUID, reason: str
) -> PointTransaction:
    if not reason or len(reason.strip()) < 3:
        raise BadRequestError("A reason is required to reverse points.", code="REASON_REQUIRED")
    assignment = db.get(Assignment, assignment_id)
    if assignment is None:
        raise NotFoundError("Assignment not found.", code="ASSIGNMENT_NOT_FOUND")
    reverse_ref = f"reverse:{assignment_id}"
    if _existing_reference(db, reverse_ref) is not None:
        raise ConflictError("Points for this assignment were already reversed.", code="ALREADY_REVERSED")

    txns = db.scalars(
        select(PointTransaction).where(
            PointTransaction.assignment_id == assignment_id,
            PointTransaction.txn_type.in_([PointTxnType.AWARD, PointTxnType.FEEDBACK_BONUS]),
        )
    ).all()
    total = sum(t.points for t in txns if t.points > 0)
    if total <= 0:
        raise ConflictError("No award transactions exist for this assignment.", code="NOTHING_TO_REVERSE")

    reversal = PointTransaction(
        volunteer_id=assignment.volunteer_id,
        assignment_id=assignment_id,
        txn_type=PointTxnType.REVERSAL,
        points=-total,
        reason=f"Points reversed by support: {reason.strip()[:200]}",
        reference=reverse_ref,
        created_by_id=admin.id,
    )
    db.add(reversal)
    db.flush()
    create_notification(
        db,
        assignment.volunteer_id,
        "points.reversed",
        "Points reversed",
        f"{-total} points were reversed after a review. Reason: {reason.strip()[:200]}",
        data={"assignment_id": str(assignment_id), "points": -total},
    )
    return reversal


@dataclass(frozen=True)
class LeaderboardEntry:
    rank: int
    account_id: uuid.UUID
    display_name: str
    points: int
    completed_tasks: int
    volunteer_code: str | None


def _approved_verification_subquery():
    return (
        select(IdentityVerification.account_id)
        .where(
            IdentityVerification.role == AccountRole.VOLUNTEER,
            IdentityVerification.status == VerificationStatus.APPROVED,
            or_(IdentityVerification.expires_at.is_(None), IdentityVerification.expires_at > utcnow()),
        )
    )


def leaderboard(db: Session, limit: int = 50) -> list[LeaderboardEntry]:
    """Opted-in, verified adult volunteers only. Minors and non-opt-ins never appear."""
    min_tasks = int(get_setting(db, "leaderboard_min_tasks"))
    earned = (
        select(
            PointTransaction.volunteer_id.label("volunteer_id"),
            func.coalesce(func.sum(PointTransaction.points), 0).label("earned"),
        )
        .where(PointTransaction.points > 0)
        .group_by(PointTransaction.volunteer_id)
        .subquery()
    )
    rows = db.execute(
        select(Account, VolunteerProfile, func.coalesce(earned.c.earned, 0).label("earned"))
        .join(VolunteerProfile, VolunteerProfile.account_id == Account.id)
        .outerjoin(earned, earned.c.volunteer_id == Account.id)
        .where(
            Account.role == AccountRole.VOLUNTEER,
            Account.status == AccountStatus.ACTIVE,
            Account.id.in_(_approved_verification_subquery()),
            VolunteerProfile.leaderboard_opt_in.is_(True),
            VolunteerProfile.volunteer_type == VolunteerType.ADULT,
            VolunteerProfile.completed_tasks_count >= min_tasks,
        )
        .order_by(
            func.coalesce(earned.c.earned, 0).desc(),
            VolunteerProfile.completed_tasks_count.desc(),
            Account.id.asc(),
        )
        .limit(limit)
    ).all()

    entries: list[LeaderboardEntry] = []
    for index, (account, profile, points) in enumerate(rows, start=1):
        entries.append(
            LeaderboardEntry(
                rank=index,
                account_id=account.id,
                display_name=display_name_for(account.full_name),
                points=int(points or 0),
                completed_tasks=profile.completed_tasks_count,
                volunteer_code=profile.volunteer_code,
            )
        )
    return entries


def display_name_for(full_name: str) -> str:
    parts = [p for p in full_name.strip().split() if p]
    if not parts:
        return "Volunteer"
    if len(parts) == 1:
        return parts[0]
    return f"{parts[0]} {parts[-1][0].upper()}."
