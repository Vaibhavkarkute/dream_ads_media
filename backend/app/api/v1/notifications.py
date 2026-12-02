"""Account-scoped in-app notifications."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_active_user
from app.db import get_db
from app.models.entities import Notification

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _serialize(row: Notification) -> dict:
    return {"id": row.id, "event_type": row.event_type, "title": row.title,
            "body": row.body, "channel": row.channel, "is_read": row.is_read,
            "created_at": row.created_at.isoformat() if row.created_at else None}


@router.get("/mine")
def list_my_notifications(user=Depends(get_current_active_user), session: Session = Depends(get_db)):
    rows = session.scalars(select(Notification).where(
        Notification.user_id == int(user["sub"]), Notification.is_deleted.is_(False)
    ).order_by(Notification.created_at.desc(), Notification.id.desc()).limit(100)).all()
    return {"unread_count": sum(1 for row in rows if not row.is_read), "items": [_serialize(row) for row in rows]}


@router.patch("/mine/{notification_id}/read")
def mark_notification_read(notification_id: int, user=Depends(get_current_active_user), session: Session = Depends(get_db)):
    row = session.scalar(select(Notification).where(
        Notification.id == notification_id, Notification.user_id == int(user["sub"]),
        Notification.is_deleted.is_(False),
    ).with_for_update())
    if row is None:
        raise HTTPException(status_code=404, detail="Notification not found.")
    row.is_read = True
    session.commit()
    session.refresh(row)
    return _serialize(row)
