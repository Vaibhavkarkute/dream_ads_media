#!/usr/bin/env python3
"""Grant the protected developer role to an existing account after owner verification.

Usage: APP_ENV=production DATABASE_URL=... python scripts/grant_developer_role.py \
  --owner-email owner@example.com --developer-email engineer@example.com
"""
from __future__ import annotations

import argparse
import sys

from sqlalchemy import select

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "backend"))
from app.db import SessionLocal
from app.models.entities import AuditLog, Role, User, UserRole


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-email", required=True)
    parser.add_argument("--developer-email", required=True)
    args = parser.parse_args()
    with SessionLocal() as session:
        owner = session.scalar(select(User).where(User.email == args.owner_email.lower(), User.is_active.is_(True), User.is_deleted.is_(False)))
        target = session.scalar(select(User).where(User.email == args.developer_email.lower(), User.is_active.is_(True), User.is_deleted.is_(False)))
        if owner is None or target is None:
            parser.error("Both emails must belong to existing active accounts.")
        owner_role = session.scalar(select(Role).where(Role.name == "owner", Role.is_deleted.is_(False)))
        developer_role = session.scalar(select(Role).where(Role.name == "developer", Role.is_deleted.is_(False)))
        if owner_role is None or developer_role is None:
            parser.error("Run database migration 006_developer_control_plane first.")
        owner_membership = session.scalar(select(UserRole).where(UserRole.user_id == owner.id, UserRole.role_id == owner_role.id, UserRole.is_deleted.is_(False)))
        if owner_membership is None:
            parser.error("The owner email does not hold the owner role.")
        membership = session.scalar(select(UserRole).where(UserRole.user_id == target.id, UserRole.role_id == developer_role.id))
        if membership and not membership.is_deleted:
            print("The account already has developer access.")
            return 0
        if membership:
            membership.is_deleted = False
        else:
            session.add(UserRole(user_id=target.id, role_id=developer_role.id))
        session.add(AuditLog(actor_user_id=owner.id, actor_role="owner", action="role.grant", entity_type="user", entity_id=str(target.id), metadata_json='{"role":"developer","source":"owner_verified_cli"}'))
        session.commit()
        print(f"Granted developer access to {target.email}; recorded owner audit event.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
