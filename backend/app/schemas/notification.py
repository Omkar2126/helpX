"""Notification schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import ORMModel


class NotificationRead(ORMModel):
    id: uuid.UUID
    type: str
    title: str
    body: str
    data: dict
    created_at: datetime
    read_at: datetime | None = None


class NotificationListMeta(BaseModel):
    unread: int
