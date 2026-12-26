"""Append-only request timeline events."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models.requests import HelpRequest, RequestEvent

# Bound payload values so free-text can never leak PII/secrets into the timeline.
_MAX_STRING = 300


def _sanitise(value: Any, depth: int = 0) -> Any:
    if depth > 3:
        return None
    if isinstance(value, str):
        return value[:_MAX_STRING]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, dict):
        return {str(k)[:60]: _sanitise(v, depth + 1) for k, v in list(value.items())[:20]}
    if isinstance(value, (list, tuple)):
        return [_sanitise(v, depth + 1) for v in list(value)[:20]]
    return str(value)[:_MAX_STRING]


def add_request_event(
    db: Session,
    request: HelpRequest,
    event_type: str,
    *,
    actor_id: uuid.UUID | None = None,
    payload: dict[str, Any] | None = None,
) -> RequestEvent:
    event = RequestEvent(
        request_id=request.id,
        actor_id=actor_id,
        event_type=event_type[:48],
        payload=_sanitise(payload or {}),
    )
    db.add(event)
    return event
