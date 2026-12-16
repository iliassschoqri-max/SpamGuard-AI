"""User notifications (alerts) endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.deps import CurrentUser, DbSession
from app.models import Notification
from app.schemas import NotificationOut

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=list[NotificationOut])
def list_notifications(
    current_user: CurrentUser, db: DbSession, unread_only: bool = False, limit: int = 30
) -> list[NotificationOut]:
    stmt = select(Notification).where(Notification.user_id == current_user.id)
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    notifications = db.execute(
        stmt.order_by(Notification.created_at.desc()).limit(max(1, min(limit, 100)))
    ).scalars().all()
    return [NotificationOut.model_validate(n) for n in notifications]


@router.post("/{notification_id}/read")
def mark_read(notification_id: int, current_user: CurrentUser, db: DbSession) -> dict:
    notification = db.get(Notification, notification_id)
    if notification is None or notification.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Notification introuvable")
    notification.is_read = True
    db.commit()
    return {"ok": True}


@router.post("/read-all")
def mark_all_read(current_user: CurrentUser, db: DbSession) -> dict:
    notifications = db.execute(
        select(Notification).where(
            Notification.user_id == current_user.id, Notification.is_read.is_(False)
        )
    ).scalars().all()
    for notification in notifications:
        notification.is_read = True
    db.commit()
    return {"ok": True, "updated": len(notifications)}
