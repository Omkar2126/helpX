"""In-app notifications, notification preferences and push-device registration."""


import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.deps import ActiveAccount, DbSession, PaginationDep
from app.core.errors import NotFoundError
from app.core.time import utcnow
from app.models.notifications import Notification, PushDevice
from app.schemas.auth import DeviceRead, DeviceRegisterRequest, NotificationPreferences
from app.schemas.common import MessageResponse
from app.schemas.notification import NotificationListMeta, NotificationRead
from app.services.accounts import deactivate_device, register_device, update_notification_preferences
from app.services.notifications import merged_preferences

router = APIRouter(prefix="/notifications", tags=["notifications"])
devices_router = APIRouter(prefix="/devices", tags=["notifications"])


class NotificationPage(BaseModel):
    items: list[NotificationRead]
    total: int
    page: int
    page_size: int
    unread: int


@router.get("", response_model=NotificationPage)
def list_notifications(
    account: ActiveAccount,
    db: DbSession,
    pagination: PaginationDep,
    unread_only: Annotated[bool, Query()] = False,
) -> NotificationPage:
    conditions = [Notification.account_id == account.id]
    if unread_only:
        conditions.append(Notification.read_at.is_(None))
    base = select(Notification).where(*conditions)
    total = int(db.scalar(select(func.count()).select_from(base.subquery())) or 0)
    items = db.scalars(
        base.order_by(Notification.created_at.desc(), Notification.id.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
    ).all()
    unread = int(
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.account_id == account.id, Notification.read_at.is_(None)
            )
        )
        or 0
    )
    return NotificationPage(
        items=[NotificationRead.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        unread=unread,
    )


@router.post("/read-all", response_model=MessageResponse)
def mark_all_read(account: ActiveAccount, db: DbSession) -> MessageResponse:
    now = utcnow()
    rows = db.scalars(
        select(Notification).where(
            Notification.account_id == account.id, Notification.read_at.is_(None)
        )
    ).all()
    for row in rows:
        row.read_at = now
    db.flush()
    return MessageResponse(message=f"Marked {len(rows)} notification(s) as read.", code="READ_ALL")


@router.post("/{notification_id}/read", response_model=NotificationRead)
def mark_read(notification_id: uuid.UUID, account: ActiveAccount, db: DbSession) -> NotificationRead:
    notification = db.get(Notification, notification_id)
    if notification is None or notification.account_id != account.id:
        raise NotFoundError("Notification not found.", code="NOTIFICATION_NOT_FOUND")
    if notification.read_at is None:
        notification.read_at = utcnow()
        db.flush()
    return NotificationRead.model_validate(notification)


@router.get("/preferences", response_model=NotificationPreferences)
def get_preferences(account: ActiveAccount) -> NotificationPreferences:
    return NotificationPreferences(**merged_preferences(account.notification_preferences))


@router.put("/preferences", response_model=NotificationPreferences)
def put_preferences(
    payload: NotificationPreferences, account: ActiveAccount, db: DbSession
) -> NotificationPreferences:
    saved = update_notification_preferences(db, account, payload)
    return NotificationPreferences(**saved)


# ── Devices ─────────────────────────────────────────────────────
@devices_router.post("", response_model=DeviceRead, status_code=status.HTTP_201_CREATED)
def register_push_device(payload: DeviceRegisterRequest, account: ActiveAccount, db: DbSession) -> DeviceRead:
    device = register_device(
        db,
        account,
        platform=payload.platform,
        provider=payload.provider,
        token=payload.token,
        device_id=payload.device_id,
    )
    return DeviceRead.model_validate(device)


@devices_router.get("", response_model=list[DeviceRead])
def list_devices(account: ActiveAccount, db: DbSession) -> list[DeviceRead]:
    rows = db.scalars(
        select(PushDevice)
        .where(PushDevice.account_id == account.id, PushDevice.is_active.is_(True))
        .order_by(PushDevice.last_seen_at.desc())
    ).all()
    return [DeviceRead.model_validate(row) for row in rows]


@devices_router.delete("/{device_id}", response_model=MessageResponse)
def delete_device(device_id: uuid.UUID, account: ActiveAccount, db: DbSession) -> MessageResponse:
    deactivate_device(db, account, device_id)
    return MessageResponse(message="Device deactivated.", code="DEVICE_DEACTIVATED")
