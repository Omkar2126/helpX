"""Append-only audit log and admin action trail."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.context import client_ip_ctx
from app.models.account import Account
from app.models.safety import AdminAction, AuditLog


def record_audit(
    db: Session,
    action: str,
    *,
    actor: Account | None = None,
    actor_id: uuid.UUID | None = None,
    actor_role: str | None = None,
    entity_type: str | None = None,
    entity_id: Any = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> AuditLog:
    """Append an audit row inside the caller's transaction. Never raises on optional fields."""
    resolved_actor_id = actor.id if actor is not None else actor_id
    resolved_role = actor_role or (actor.role if actor is not None else None)
    entry = AuditLog(
        actor_id=resolved_actor_id,
        actor_role=str(resolved_role) if resolved_role is not None else None,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        ip_address=ip_address or client_ip_ctx.get(),
        user_agent=(user_agent or "")[:255] or None,
        details=details or {},
    )
    db.add(entry)
    return entry


def record_admin_action(
    db: Session,
    admin: Account,
    action: str,
    entity_type: str,
    entity_id: Any,
    *,
    reason: str = "",
    details: dict[str, Any] | None = None,
) -> AdminAction:
    entry = AdminAction(
        admin_id=admin.id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        reason=reason or "",
        details=details or {},
    )
    db.add(entry)
    record_audit(
        db,
        f"admin.{action}",
        actor=admin,
        entity_type=entity_type,
        entity_id=entity_id,
        details={"reason": reason, **(details or {})},
    )
    return entry
