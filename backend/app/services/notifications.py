"""Persist in-app notifications for the people responsible for each workflow."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Notification, Role, User, UserRole


def notify_roles(session: Session, role_names: set[str], *, event_type: str, title: str, body: str) -> int:
    if not role_names:
        return 0
    user_ids = session.scalars(
        select(UserRole.user_id)
        .join(Role, Role.id == UserRole.role_id)
        .join(User, User.id == UserRole.user_id)
        .where(Role.name.in_(role_names), Role.is_deleted.is_(False),
               UserRole.is_deleted.is_(False), User.is_deleted.is_(False), User.is_active.is_(True))
        .distinct()
    ).all()
    for user_id in user_ids:
        session.add(Notification(user_id=user_id, event_type=event_type, title=title,
                                 body=body[:4000], channel="in_app", is_read=False))
    return len(user_ids)


def notify_user(session: Session, user_id: int, *, event_type: str, title: str, body: str) -> None:
    session.add(Notification(user_id=user_id, event_type=event_type, title=title,
                             body=body[:4000], channel="in_app", is_read=False))
