"""Idempotently seed development RBAC records via ``python -m app.seed``.

Inventory fixtures are loaded by the in-memory marketplace adapter, not by this
database command. This command does not create owner, vendor, employee, customer,
booking, invoice, or payment records; those require real approved source data.
"""
import json
import os
from sqlalchemy import select

from app.core.security import ROLE_PERMISSIONS
from app.db import SessionLocal
from app.models.entities import Permission, Role, RolePermission
from app.core.config import settings


def run_seed():
    if settings.APP_ENV.lower() in {"production", "prod"}:
        raise RuntimeError("Demo/development seeding is disabled in production. Use the bootstrap CLI for required RBAC and owner setup.")
    seed_file = os.path.join(os.path.dirname(__file__), "seed_data.json")
    if not os.path.exists(seed_file):
        raise FileNotFoundError(f"Missing seed_data.json at {seed_file}")
    with open(seed_file, "r", encoding="utf-8") as f:
        json.load(f)  # Fail fast if the bundled seed file is malformed.
    seeded_roles = 0
    seeded_permissions = 0
    seeded_bindings = 0
    with SessionLocal() as session:
        roles_by_name = {}
        role_names = ["customer", "vendor", *ROLE_PERMISSIONS.keys()]
        for role_name in dict.fromkeys(role_names):
            role = session.scalar(select(Role).where(Role.name == role_name))
            if role is None:
                role = Role(name=role_name, description=f"Default {role_name.replace('_', ' ')} role")
                session.add(role)
                session.flush()
                seeded_roles += 1
            roles_by_name[role_name] = role

        permissions_by_code = {}
        all_permissions = sorted({permission for permissions in ROLE_PERMISSIONS.values() for permission in permissions})
        for code in all_permissions:
            permission = session.scalar(select(Permission).where(Permission.code == code))
            if permission is None:
                permission = Permission(code=code, module=code.split(":", 1)[0], description=code.replace(":", " "))
                session.add(permission)
                session.flush()
                seeded_permissions += 1
            permissions_by_code[code] = permission

        for role_name, permissions in ROLE_PERMISSIONS.items():
            role = roles_by_name.get(role_name)
            if role is None:
                continue
            for code in permissions:
                permission = permissions_by_code[code]
                binding = session.scalar(
                    select(RolePermission).where(
                        RolePermission.role_id == role.id,
                        RolePermission.permission_id == permission.id,
                    )
                )
                if binding is None:
                    session.add(RolePermission(role_id=role.id, permission_id=permission.id))
                    seeded_bindings += 1
        session.commit()
    print(
        "[DreamsAdverstings Seed] RBAC seed complete "
        f"(roles={seeded_roles}, permissions={seeded_permissions}, bindings={seeded_bindings})."
    )


if __name__ == "__main__":
    run_seed()
