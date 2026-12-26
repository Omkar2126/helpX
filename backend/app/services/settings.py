"""Runtime-configurable platform settings (DB overrides with typed defaults)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import BadRequestError
from app.core.time import utcnow
from app.models.safety import PlatformSetting

# key -> (default value, python type, description)
DEFAULT_SETTINGS: dict[str, tuple[Any, type, str]] = {
    # Matching
    "matching_radius_km": (10.0, float, "Maximum distance used by the matching engine."),
    "max_matching_radius_km": (50.0, float, "Hard upper bound for matching radius."),
    "max_active_tasks_per_volunteer": (3, int, "Workload cap: active assignments per volunteer."),
    "request_broadcast_limit": (20, int, "How many top matched volunteers are notified of a new request."),
    "weight_distance": (40.0, float, "Ranking weight: proximity."),
    "weight_skills": (25.0, float, "Ranking weight: skill/qualification fit."),
    "weight_experience": (15.0, float, "Ranking weight: completed task experience."),
    "weight_rating": (10.0, float, "Ranking weight: citizen rating."),
    "weight_availability": (10.0, float, "Ranking weight: remaining workload capacity."),
    # Requests
    "request_expiry_hours": (72, int, "Open requests expire after this many hours."),
    "offer_expiry_hours": (24, int, "Pending offers expire with the request."),
    "task_proof_required": (True, bool, "Volunteers must upload a completion photo before finishing."),
    # SOS
    "sos_radius_km": (5.0, float, "Radius for alerting volunteers to an SOS."),
    "sos_ack_timeout_seconds": (120, int, "Seconds without acknowledgement before admin escalation."),
    "sos_expiry_minutes": (120, int, "SOS events expire automatically after this duration."),
    "sos_max_recipients": (20, int, "Maximum volunteers alerted per SOS."),
    "sos_min_completed_tasks": (1, int, "Completed tasks (or an emergency qualification) required to receive SOS alerts."),
    "sos_min_volunteer_rating": (0.0, float, "Minimum average rating for SOS experience eligibility (0 disables)."),
    "default_official_emergency_number": ("112", str, "Official emergency number shown for the pilot jurisdiction."),
    # Points
    "points_base": (10, int, "Base points for a citizen-confirmed completion."),
    "points_per_10_minutes": (1, int, "Duration points per started 10 minutes (capped)."),
    "points_duration_cap_minutes": (120, int, "Duration counted for points is capped at this many minutes."),
    "points_difficulty_medium": (5, int, "Difficulty bonus for medium-difficulty categories."),
    "points_difficulty_high": (10, int, "Difficulty bonus for high-difficulty categories."),
    "points_task_cap": (40, int, "Maximum base award per task."),
    "points_feedback_bonus_5": (5, int, "Feedback bonus for a 5-star rating."),
    "points_feedback_bonus_4": (2, int, "Feedback bonus for a 4-star rating."),
    "points_disabled_for_emergency": (True, bool, "Never gamify emergency/high-priority response with points."),
    # Verification
    "verification_validity_days": (730, int, "Validity window for an approved verification."),
    # Rewards
    "leaderboard_min_tasks": (0, int, "Minimum completed tasks to appear on the leaderboard."),
    # Worker
    "outbox_max_attempts": (5, int, "Outbox delivery attempts before marking failed."),
}

SETTING_KEYS = frozenset(DEFAULT_SETTINGS.keys())


def _coerce(key: str, value: Any) -> Any:
    default, expected_type, _ = DEFAULT_SETTINGS[key]
    if expected_type is bool:
        if not isinstance(value, bool):
            raise BadRequestError(f"Setting '{key}' must be a boolean.", code="INVALID_SETTING")
        return value
    if expected_type is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise BadRequestError(f"Setting '{key}' must be an integer.", code="INVALID_SETTING")
        return value
    if expected_type is float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise BadRequestError(f"Setting '{key}' must be a number.", code="INVALID_SETTING")
        return float(value)
    if expected_type is str:
        if not isinstance(value, str) or not value.strip():
            raise BadRequestError(f"Setting '{key}' must be a non-empty string.", code="INVALID_SETTING")
        return value.strip()
    return value


def get_setting(db: Session, key: str) -> Any:
    if key not in DEFAULT_SETTINGS:
        raise KeyError(f"Unknown setting: {key}")
    default, _, _ = DEFAULT_SETTINGS[key]
    row = db.get(PlatformSetting, key)
    if row is None:
        return default
    try:
        return _coerce(key, row.value)
    except BadRequestError:
        return default


def get_all_settings(db: Session) -> dict[str, Any]:
    result = {key: default for key, (default, _, _) in DEFAULT_SETTINGS.items()}
    rows = db.query(PlatformSetting).all()
    overridden: list[str] = []
    for row in rows:
        if row.key in DEFAULT_SETTINGS:
            try:
                result[row.key] = _coerce(row.key, row.value)
                overridden.append(row.key)
            except BadRequestError:
                continue
    result["_overridden"] = overridden  # type: ignore[assignment]
    return result


def describe_settings() -> list[dict[str, Any]]:
    return [
        {
            "key": key,
            "default": default,
            "type": expected_type.__name__,
            "description": description,
        }
        for key, (default, expected_type, description) in DEFAULT_SETTINGS.items()
    ]


def set_setting(db: Session, key: str, value: Any, updated_by_id=None) -> PlatformSetting:
    if key not in DEFAULT_SETTINGS:
        raise BadRequestError(f"Unknown setting '{key}'.", code="UNKNOWN_SETTING")
    coerced = _coerce(key, value)
    if key == "matching_radius_km":
        ceiling = float(get_setting(db, "max_matching_radius_km"))
        if coerced <= 0 or coerced > ceiling:
            raise BadRequestError(
                f"matching_radius_km must be > 0 and <= {ceiling}.", code="INVALID_SETTING"
            )
    if key in ("request_expiry_hours", "offer_expiry_hours", "sos_max_recipients",
               "max_active_tasks_per_volunteer", "sos_ack_timeout_seconds", "sos_expiry_minutes"):
        if coerced <= 0:
            raise BadRequestError(f"Setting '{key}' must be positive.", code="INVALID_SETTING")
    row = db.get(PlatformSetting, key)
    now = utcnow()
    if row is None:
        row = PlatformSetting(
            key=key,
            value=coerced,
            description=DEFAULT_SETTINGS[key][2],
            updated_by_id=updated_by_id,
            updated_at=now,
        )
        db.add(row)
    else:
        row.value = coerced
        row.updated_by_id = updated_by_id
        row.updated_at = now
    db.flush()
    return row
