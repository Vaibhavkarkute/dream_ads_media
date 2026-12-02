"""Operational CLI for provisioning the first persistent owner account."""

from __future__ import annotations

import argparse
import os
import re
import secrets

from sqlalchemy import select

from app.core.config import settings
from app.core.security import ROLE_PERMISSIONS, hash_password
from app.db import SessionLocal, engine
from app.models.entities import CustomerProfile, Permission, Role, RolePermission, User, UserRole, VendorProfile


def _seed_rbac(session) -> dict[str, Role]:
    role_names = ["customer", "vendor", *ROLE_PERMISSIONS.keys()]
    roles: dict[str, Role] = {}
    for name in dict.fromkeys(role_names):
        role = session.scalar(select(Role).where(Role.name == name))
        if role is None:
            role = Role(name=name, description=f"Default {name.replace('_', ' ')} role")
            session.add(role)
            session.flush()
        roles[name] = role

    permissions: dict[str, Permission] = {}
    all_codes = sorted({code for codes in ROLE_PERMISSIONS.values() for code in codes})
    for code in all_codes:
        permission = session.scalar(select(Permission).where(Permission.code == code))
        if permission is None:
            permission = Permission(code=code, module=code.split(":", 1)[0], description=code.replace(":", " "))
            session.add(permission)
            session.flush()
        permissions[code] = permission

    for role_name, codes in ROLE_PERMISSIONS.items():
        for code in codes:
            role = roles[role_name]
            permission = permissions[code]
            binding = session.scalar(select(RolePermission).where(
                RolePermission.role_id == role.id,
                RolePermission.permission_id == permission.id,
            ))
            if binding is None:
                session.add(RolePermission(role_id=role.id, permission_id=permission.id))
    return roles


def bootstrap_owner() -> None:
    settings.validate_production()
    email = os.getenv("INITIAL_ADMIN_EMAIL", "").strip().lower()
    name = os.getenv("INITIAL_ADMIN_FULL_NAME", "Marketplace Owner").strip()
    phone = os.getenv("INITIAL_ADMIN_PHONE", "").strip() or None
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise SystemExit("Set INITIAL_ADMIN_EMAIL to a valid owner email before bootstrapping.")
    configured_password = os.getenv("INITIAL_ADMIN_PASSWORD", "")
    password = configured_password or secrets.token_urlsafe(32)
    if len(password) < 16:
        raise SystemExit("INITIAL_ADMIN_PASSWORD must contain at least 16 characters.")
    if settings.APP_ENV.lower() in {"production", "prod"} and not phone:
        raise SystemExit("Set INITIAL_ADMIN_PHONE so owner sign-in can use the configured WhatsApp one-time code flow.")

    with SessionLocal.begin() as session:
        roles = _seed_rbac(session)
        owner_role = roles["owner"]
        existing_owner = session.scalar(
            select(User.id)
            .join(UserRole, UserRole.user_id == User.id)
            .where(UserRole.role_id == owner_role.id, User.is_deleted.is_(False))
            .limit(1)
        )
        if existing_owner is not None:
            raise SystemExit("An owner account already exists; bootstrap is single-use.")
        if session.scalar(select(User.id).where(User.email == email)) is not None:
            raise SystemExit("That email already belongs to an account; use a different owner email.")

        user = User(
            email=email,
            password_hash=hash_password(password),
            full_name=name,
            phone=phone,
            is_active=True,
            is_email_verified=True,
            is_phone_verified=bool(phone),
        )
        session.add(user)
        session.flush()
        session.add(UserRole(user_id=user.id, role_id=owner_role.id))
        session.flush()
        owner_id = user.id

    print(f"Owner account created: {email} (database user id {owner_id}).")
    if not configured_password:
        print("ONE-TIME INITIAL PASSWORD (shown once; store it now):")
        print(password)
    print("Bootstrap is complete. Remove any INITIAL_ADMIN_PASSWORD from the deployment environment.")


def bootstrap_local_demo_accounts() -> None:
    """Create local-only test identities in an empty development database."""
    if settings.APP_ENV.lower() != "development":
        raise SystemExit("Local demo accounts require APP_ENV=development.")
    if engine.dialect.name not in {"sqlite", "postgresql"}:
        raise SystemExit("Local demo accounts require a SQLite or PostgreSQL database.")
    password = secrets.token_hex(12)
    entries = [
        ("owner@example.com", "Local Owner", "+919999990001", "owner"),
        ("staff@example.com", "Local Sales Staff", "+919999990002", "sales_executive"),
        ("customer@example.com", "Local Customer", "+919999990003", "customer"),
        ("vendor@example.com", "Local Vendor", "+919999990004", "vendor"),
    ]
    with SessionLocal.begin() as session:
        if (session.scalar(select(User.id).limit(1))) is not None:
            raise SystemExit("Refusing to create demo users because this database already contains users.")
        roles = _seed_rbac(session)
        for email, name, phone, role_name in entries:
            user = User(email=email, password_hash=hash_password(password), full_name=name, phone=phone,
                        is_active=True, is_email_verified=True, is_phone_verified=True)
            session.add(user)
            session.flush()
            session.add(UserRole(user_id=user.id, role_id=roles[role_name].id))
            if role_name == "customer":
                session.add(CustomerProfile(user_id=user.id, company_name="Local Demo Advertiser", city="Pune"))
            elif role_name == "vendor":
                session.add(VendorProfile(user_id=user.id, business_name="Local Demo Media Owner",
                                          pmc_license_no="LOCAL-DEMO-APPROVED", verification_status="Approved",
                                          headquarters_city="Pune"))
    print("LOCAL DEVELOPMENT ACCOUNTS ONLY — never use these identities in production.")
    print(f"Temporary password (same for all four accounts): {password}")
    for email, _, _, role in entries:
        print(f"{role}: {email}")
    print("For staff and owner sign-in, use the temporary WhatsApp code 123456 when DEV_OTP_BYPASS_CODE=123456.")


def bootstrap_local_developer_account() -> None:
    """Create a local-only developer identity in a development database."""
    if settings.APP_ENV.lower() != "development":
        raise SystemExit("Local developer access requires APP_ENV=development.")
    if engine.dialect.name not in {"sqlite", "postgresql"}:
        raise SystemExit("Local developer access requires a SQLite or PostgreSQL database.")

    email = os.getenv("LOCAL_DEVELOPER_EMAIL", "developer@example.com").strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise SystemExit("LOCAL_DEVELOPER_EMAIL must be a valid email address.")
    password = secrets.token_urlsafe(18)
    with SessionLocal.begin() as session:
        if session.scalar(select(User.id).where(User.email == email)) is not None:
            raise SystemExit("That email already belongs to an account; refusing to change its access.")
        roles = _seed_rbac(session)
        user = User(
            email=email,
            password_hash=hash_password(password),
            full_name="Local Developer",
            phone="+919999990005",
            is_active=True,
            is_email_verified=True,
            is_phone_verified=True,
        )
        session.add(user)
        session.flush()
        session.add(UserRole(user_id=user.id, role_id=roles["developer"].id))

    print("LOCAL DEVELOPMENT DEVELOPER ACCOUNT ONLY — never use in production.")
    print(f"Developer account: {email}")
    print("ONE-TIME PASSWORD (shown once; store it now):")
    print(password)
    print("Sign in using the Staff option and enter 123456 as the local one-time code.")


LOCAL_DEMO_LISTING_COUNT = 6


def bootstrap_local_demo_listings() -> None:
    """Publish a few sample placements as real, reservable listings of the local demo vendor.

    Sample (seed) inventory is never reservable, so without this a local checkout cannot be tried end to end.
    Development only; idempotent (existing asset codes are left alone).
    """
    import datetime
    import json
    import pathlib

    from app.models.entities import Area, City, MediaAsset, MediaAvailability, MediaCategory, MediaPricing

    if settings.APP_ENV.lower() != "development":
        raise SystemExit("Local demo listings require APP_ENV=development.")
    fixtures = json.loads((pathlib.Path(__file__).resolve().parent / "seed_data.json").read_text(encoding="utf-8"))
    chosen = [row for row in fixtures if row.get("city") == "Pune" and not row.get("is_digital")][:LOCAL_DEMO_LISTING_COUNT]
    created = []
    with SessionLocal.begin() as session:
        vendor = session.scalar(select(VendorProfile).join(User, User.id == VendorProfile.user_id)
                                .where(User.email == "vendor@example.com"))
        if vendor is None:
            raise SystemExit("Run `python -m app.cli bootstrap-local-demo-accounts` first (it creates vendor@example.com).")
        city = session.scalar(select(City).where(City.name == "Pune"))
        if city is None:
            city = City(name="Pune", state="Maharashtra", is_active=True)
            session.add(city)
            session.flush()
        for row in chosen:
            if session.scalar(select(MediaAsset.id).where(MediaAsset.asset_code == row["id"])) is not None:
                continue
            slug = re.sub(r"[^a-z0-9]+", "-", row["media_category"].lower()).strip("-")
            category = session.scalar(select(MediaCategory).where(MediaCategory.slug == slug))
            if category is None:
                category = MediaCategory(slug=slug, name=row["media_category"], is_digital=False)
                session.add(category)
                session.flush()
            area = session.scalar(select(Area).where(Area.city_id == city.id, Area.name == row["area"]))
            if area is None:
                area = Area(city_id=city.id, name=row["area"], center_lat=row["lat"], center_lng=row["lng"])
                session.add(area)
                session.flush()
            asset = MediaAsset(asset_code=row["id"], vendor_id=vendor.id, city_id=city.id, area_id=area.id,
                               category_id=category.id, title=row["title"], format_type=row["format_code"],
                               is_digital=False, width_ft=row["width_ft"], height_ft=row["height_ft"],
                               quantity=row["qty"], area_sqft=row["area_sqft"], latitude=row["lat"], longitude=row["lng"],
                               verification_status="Approved", is_demo_data=False)
            session.add(asset)
            session.flush()
            session.add_all([
                MediaPricing(asset_id=asset.id, display_cost_monthly=row["display_cost_pm"],
                             installation_charge=row["installation_cost"], printing_charge=row["printing_cost"],
                             production_charge=0, min_booking_days=row.get("min_booking_days") or 30, currency="INR"),
                MediaAvailability(asset_id=asset.id, available_from=datetime.date.today(), available_to=None,
                                  is_immediate=True, status="Available"),
            ])
            created.append(f"{row['id']} · {row['title']} · {row['area']}")
    print(f"Local demo listings: {len(created)} published for vendor@example.com" + (":" if created else " (already present)."))
    for line in created:
        print(f"  {line}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    parser.add_argument("command", choices=[
        "bootstrap-owner", "bootstrap-local-demo-accounts", "bootstrap-local-developer-account",
        "bootstrap-local-demo-listings",
    ])
    args = parser.parse_args()
    if args.command == "bootstrap-owner":
        bootstrap_owner()
    elif args.command == "bootstrap-local-demo-accounts":
        bootstrap_local_demo_accounts()
    elif args.command == "bootstrap-local-developer-account":
        bootstrap_local_developer_account()
    elif args.command == "bootstrap-local-demo-listings":
        bootstrap_local_demo_listings()


if __name__ == "__main__":
    main()
