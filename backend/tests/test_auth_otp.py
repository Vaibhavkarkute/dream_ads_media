"""Regression coverage for OTP registration, resend, and staff login."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import auth as auth_module
from app.api.routes import app
from app.core.security import hash_password
from app.db import get_db
from app.models.entities import Base, Role, User, UserRole


@pytest.fixture
def auth_client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    def override_get_db():
        session = sessions()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


@pytest.mark.parametrize("portal", ["customer", "vendor"])
def test_registration_resend_only_accepts_latest_code(auth_client, monkeypatch, portal):
    monkeypatch.setattr(auth_module.settings, "DEV_OTP_ECHO", True)
    monkeypatch.setattr(auth_module.settings, "APP_ENV", "development")
    codes = iter([111111, 222222])
    monkeypatch.setattr(auth_module.secrets, "randbelow", lambda _limit: next(codes))

    payload = {
        "portal": portal,
        "email": f"{portal}@example.com",
        "password": "LocalAccountPassword#2026",
        "full_name": "Local Test Account",
        "company": "Pune Test Company",
        "phone": "+919876543210",
        "pmc_license": "LOCAL-PERMIT-01" if portal == "vendor" else "",
    }
    registered = auth_client.post("/api/v1/auth/register", json=payload)
    assert registered.status_code == 202, registered.text
    old_code = registered.json()["debug_code"]

    resent = auth_client.post("/api/v1/auth/otp/request", json={
        "portal": portal,
        "email": payload["email"],
        "purpose": "registration",
    })
    assert resent.status_code == 202, resent.text
    new_code = resent.json()["debug_code"]
    assert new_code != old_code

    stale = auth_client.post("/api/v1/auth/otp/verify", json={
        "email": payload["email"], "code": old_code, "purpose": "registration",
    })
    assert stale.status_code == 401

    verified = auth_client.post("/api/v1/auth/otp/verify", json={
        "email": payload["email"], "code": new_code, "purpose": "registration",
    })
    assert verified.status_code == 200, verified.text
    assert verified.json()["verified"] is True
    if portal == "vendor":
        assert verified.json()["kyc_status"] == "PENDING_APPROVAL"
    else:
        assert verified.json()["portal"] == "customer"


def test_staff_login_resend_only_accepts_latest_code(auth_client, monkeypatch):
    monkeypatch.setattr(auth_module.settings, "DEV_OTP_ECHO", True)
    monkeypatch.setattr(auth_module.settings, "APP_ENV", "development")
    codes = iter([333333, 444444])
    monkeypatch.setattr(auth_module.secrets, "randbelow", lambda _limit: next(codes))

    dependency = app.dependency_overrides[get_db]()
    session = next(dependency)
    try:
        role = Role(name="sales_executive", description="OTP test role")
        session.add(role)
        session.flush()
        user = User(
            email="staff@example.com",
            password_hash=hash_password("LocalStaffPassword#2026"),
            full_name="Local Test Staff",
            phone="+919876543211",
            is_active=True,
            is_email_verified=True,
            is_phone_verified=True,
        )
        session.add(user)
        session.flush()
        session.add(UserRole(user_id=user.id, role_id=role.id))
        session.commit()
    finally:
        dependency.close()

    first = auth_client.post("/api/v1/auth/otp/request", json={
        "portal": "admin", "email": "staff@example.com", "purpose": "login",
    })
    second = auth_client.post("/api/v1/auth/otp/request", json={
        "portal": "admin", "email": "staff@example.com", "purpose": "login",
    })
    old_code = first.json()["debug_code"]
    new_code = second.json()["debug_code"]
    assert old_code != new_code

    credentials = {"portal": "admin", "email": "staff@example.com", "password": "LocalStaffPassword#2026"}
    stale = auth_client.post("/api/v1/auth/login", json={**credentials, "two_factor_pin": old_code})
    assert stale.status_code == 401
    current = auth_client.post("/api/v1/auth/login", json={**credentials, "two_factor_pin": new_code})
    assert current.status_code == 200, current.text
    assert current.json()["role"] == "sales_executive"


@pytest.mark.parametrize("portal", ["customer", "vendor"])
def test_local_bypass_code_verifies_new_customer_and_vendor(auth_client, monkeypatch, portal):
    monkeypatch.setattr(auth_module.settings, "DEV_OTP_ECHO", True)
    monkeypatch.setattr(auth_module.settings, "DEV_OTP_BYPASS_CODE", "123456")
    monkeypatch.setattr(auth_module.settings, "APP_ENV", "development")
    payload = {
        "portal": portal,
        "email": f"bypass-{portal}@example.com",
        "password": "LocalAccountPassword#2026",
        "full_name": "Local Test Account",
        "company": "Pune Test Company",
        "phone": "+919876543210",
        "pmc_license": "LOCAL-PERMIT-01" if portal == "vendor" else "",
    }
    registered = auth_client.post("/api/v1/auth/register", json=payload)
    assert registered.status_code == 202, registered.text

    verified = auth_client.post("/api/v1/auth/otp/verify", json={
        "email": payload["email"], "code": "123456", "purpose": "registration",
    })
    assert verified.status_code == 200, verified.text
    assert verified.json()["verified"] is True


def test_local_bypass_code_is_ignored_in_production(auth_client, monkeypatch):
    monkeypatch.setattr(auth_module.settings, "DEV_OTP_ECHO", True)
    monkeypatch.setattr(auth_module.settings, "DEV_OTP_BYPASS_CODE", "123456")
    monkeypatch.setattr(auth_module.settings, "APP_ENV", "development")
    payload = {
        "portal": "customer",
        "email": "production-bypass@example.com",
        "password": "LocalAccountPassword#2026",
        "full_name": "Local Test Account",
        "company": "Pune Test Company",
        "phone": "+919876543210",
    }
    registered = auth_client.post("/api/v1/auth/register", json=payload)
    assert registered.status_code == 202, registered.text
    monkeypatch.setattr(auth_module.settings, "APP_ENV", "production")
    rejected = auth_client.post("/api/v1/auth/otp/verify", json={
        "email": payload["email"], "code": "123456", "purpose": "registration",
    })
    assert rejected.status_code == 401


def test_local_bypass_code_allows_staff_login_without_whatsapp(auth_client, monkeypatch):
    monkeypatch.setattr(auth_module.settings, "DEV_OTP_BYPASS_CODE", "123456")
    monkeypatch.setattr(auth_module.settings, "APP_ENV", "development")
    dependency = app.dependency_overrides[get_db]()
    session = next(dependency)
    try:
        role = Role(name="sales_executive", description="OTP test role")
        session.add(role)
        session.flush()
        user = User(
            email="staff-bypass@example.com",
            password_hash=hash_password("LocalAccountPassword#2026"),
            full_name="Local Test Staff",
            phone="+919876543212",
            is_active=True,
            is_email_verified=True,
            is_phone_verified=True,
        )
        session.add(user)
        session.flush()
        session.add(UserRole(user_id=user.id, role_id=role.id))
        session.commit()
    finally:
        dependency.close()

    response = auth_client.post("/api/v1/auth/login", json={
        "portal": "admin",
        "requested_staff_role": "staff",
        "email": "staff-bypass@example.com",
        "password": "LocalAccountPassword#2026",
        "two_factor_pin": "123456",
    })
    assert response.status_code == 200, response.text
    assert response.json()["role"] == "sales_executive"
    assert response.json()["portal_scope"] == "STAFF"


def test_staff_owner_and_developer_login_selection_is_role_scoped(auth_client, monkeypatch):
    monkeypatch.setattr(auth_module.settings, "DEV_OTP_BYPASS_CODE", "123456")
    monkeypatch.setattr(auth_module.settings, "APP_ENV", "development")
    dependency = app.dependency_overrides[get_db]()
    session = next(dependency)
    try:
        owner_role = Role(name="owner", description="Test owner")
        staff_role = Role(name="sales_manager", description="Test staff")
        developer_role = Role(name="developer", description="Test developer")
        session.add_all([owner_role, staff_role, developer_role])
        session.flush()
        for email, name, phone, role in [
            ("portal-owner@example.com", "Test Owner", "+919876543221", owner_role),
            ("portal-staff@example.com", "Test Staff", "+919876543222", staff_role),
            ("portal-developer@example.com", "Test Developer", "+919876543223", developer_role),
        ]:
            account = User(email=email, password_hash=hash_password("LocalAccountPassword#2026"),
                           full_name=name, phone=phone, is_active=True, is_phone_verified=True)
            session.add(account)
            session.flush()
            session.add(UserRole(user_id=account.id, role_id=role.id))
        session.commit()
    finally:
        dependency.close()

    owner = auth_client.post("/api/v1/auth/login", json={
        "portal": "admin", "requested_staff_role": "owner", "email": "portal-owner@example.com",
        "password": "LocalAccountPassword#2026", "two_factor_pin": "123456",
    })
    staff = auth_client.post("/api/v1/auth/login", json={
        "portal": "admin", "requested_staff_role": "staff", "email": "portal-staff@example.com",
        "password": "LocalAccountPassword#2026", "two_factor_pin": "123456",
    })
    developer = auth_client.post("/api/v1/auth/login", json={
        "portal": "admin", "requested_staff_role": "developer", "email": "portal-developer@example.com",
        "password": "LocalAccountPassword#2026", "two_factor_pin": "123456",
    })
    wrong_selection = auth_client.post("/api/v1/auth/login", json={
        "portal": "admin", "requested_staff_role": "owner", "email": "portal-developer@example.com",
        "password": "LocalAccountPassword#2026", "two_factor_pin": "123456",
    })
    assert owner.status_code == 200 and owner.json()["portal_scope"] == "ADMIN"
    assert staff.status_code == 200 and staff.json()["portal_scope"] == "STAFF"
    assert developer.status_code == 200 and developer.json()["role"] == "developer"
    assert developer.json()["portal_scope"] == "STAFF"
    assert wrong_selection.status_code == 403
