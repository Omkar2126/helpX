"""Small verification helpers shared by services."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.volunteer import VolunteerProfile


def generate_volunteer_code(db: Session) -> str:
    """Human-readable Volunteer ID issued on approval (e.g. HX-V-3FA9C2D1)."""
    for _ in range(10):
        code = f"HX-V-{uuid.uuid4().hex[:8].upper()}"
        exists = db.scalar(
            select(VolunteerProfile.account_id).where(VolunteerProfile.volunteer_code == code)
        )
        if exists is None:
            return code
    return f"HX-V-{uuid.uuid4().hex[:12].upper()}"
