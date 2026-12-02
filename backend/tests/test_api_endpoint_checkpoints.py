"""Route-level checkpoints for all public and authenticated API surfaces."""

import datetime as dt

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes import app
from app.core.dependencies import get_current_active_user
from app.db import get_db
from app.models.entities import (
    Area, Base, Booking, City, DeveloperIssue, MediaAsset, MediaAvailability, MediaCategory, MediaPricing,
    Notification, Role, User, UserRole, VendorProfile,
)


@pytest.fixture
def api_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_sessions = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    def override_get_db():
        session = test_sessions()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            client.test_session_factory = test_sessions
            yield client
    finally:
        app.dependency_overrides.pop(get_current_active_user, None)
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def _seed_live_checkout_inventory(api_client):
    """Customer 901, finance 902, approved vendor 904 and one live FC Road placement."""
    with api_client.test_session_factory() as session:
        session.add_all([
            User(id=901, email="checkout-customer@example.test", password_hash="test", full_name="Checkout Customer"),
            User(id=902, email="checkout-finance@example.test", password_hash="test", full_name="Finance Reviewer"),
            User(id=904, email="checkout-vendor@example.test", password_hash="test", full_name="Checkout Vendor"),
        ])
        session.flush()
        vendor = VendorProfile(user_id=904, business_name="Checkout Live Vendor", verification_status="Approved")
        city = City(name="Pune", state="Maharashtra", is_active=True)
        category = MediaCategory(slug="test-outdoor", name="Test Outdoor", is_digital=False)
        session.add_all([vendor, city, category])
        session.flush()
        area = Area(city_id=city.id, name="FC Road", center_lat=18.526, center_lng=73.842)
        session.add(area)
        session.flush()
        asset = MediaAsset(asset_code="DA-PUN-001", vendor_id=vendor.id, city_id=city.id,
            area_id=area.id, category_id=category.id, title="Live FC Road Test Placement",
            format_type="FL", is_digital=False, width_ft=20, height_ft=20, quantity=1,
            area_sqft=400, latitude=18.526, longitude=73.842, verification_status="Approved",
            is_demo_data=False)
        session.add(asset)
        session.flush()
        session.add_all([
            MediaPricing(asset_id=asset.id, display_cost_monthly=140000, installation_charge=1600,
                         printing_charge=4800, production_charge=0, min_booking_days=30, currency="INR"),
            MediaAvailability(asset_id=asset.id, available_from=dt.date.today(), available_to=None,
                              is_immediate=True, status="Available"),
        ])
        session.commit()


def test_campaign_checkout_requires_quote_and_finance_verification(api_client):
    """Customer orders stay as estimates until a quote, then cash/bank review is durable."""
    _seed_live_checkout_inventory(api_client)

    identity = {"sub": "901", "role": "customer", "portal_scope": "CUSTOMER"}
    app.dependency_overrides[get_current_active_user] = lambda: identity
    start = dt.date.today() + dt.timedelta(days=21)
    end = start + dt.timedelta(days=30)
    created = api_client.post("/api/v1/campaign-orders", json={
        "items": [{"asset_id": "DA-PUN-001"}], "start_date": start.isoformat(),
        "end_date": end.isoformat(), "idempotency_key": "checkout-flow-0000001",
    })
    assert created.status_code == 201, created.text
    order_id = created.json()["order"]["order_id"]
    estimate = created.json()["order"]["total_inr"]
    assert created.json()["order"]["payment_status"] == "NOT_STARTED"
    assert api_client.post(f"/api/v1/campaign-orders/{order_id}/checkout", json={"payment_method": "CASH"}).status_code == 409

    identity.update(sub="903", role="sales_manager", portal_scope="STAFF")
    assert api_client.patch(f"/api/v1/campaign-orders/{order_id}/status", json={"status": "IN_REVIEW"}).status_code == 200
    quote = api_client.patch(f"/api/v1/campaign-orders/{order_id}/status", json={"status": "QUOTATION_SENT", "final_total_inr": estimate})
    assert quote.status_code == 200, quote.text

    identity.update(sub="901", role="customer", portal_scope="CUSTOMER")
    missing_reference = api_client.post(f"/api/v1/campaign-orders/{order_id}/checkout", json={"payment_method": "BANK_TRANSFER"})
    assert missing_reference.status_code == 422
    hold = api_client.post(f"/api/v1/campaign-orders/{order_id}/hold", json={})
    assert hold.status_code == 200, hold.text
    assert hold.json()["hold_status"] == "ACTIVE"
    assert len(hold.json()["booking_codes"]) == 1
    submitted = api_client.post(f"/api/v1/campaign-orders/{order_id}/checkout", json={"payment_method": "BANK_TRANSFER", "payment_reference": "UTR123456"})
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "PAYMENT_REVIEW"
    assert submitted.json()["payment_status"] == "PENDING_REVIEW"
    assert api_client.get("/api/v1/campaign-orders/payment-review").status_code == 403

    identity.update(sub="902", role="finance_manager", portal_scope="STAFF")
    queue = api_client.get("/api/v1/campaign-orders/payment-review")
    assert queue.status_code == 200, queue.text
    assert any(row["order_id"] == order_id for row in queue.json())
    verified = api_client.patch(f"/api/v1/campaign-orders/{order_id}/payment-review", json={"decision": "VERIFIED", "note": "Bank credit reconciled."})
    assert verified.status_code == 200, verified.text
    assert verified.json()["payment_status"] == "VERIFIED"
    assert verified.json()["status"] == "PAYMENT_VERIFIED"
    assert verified.json()["hold_status"] == "CONFIRMED"

    identity.update(sub="901", role="customer", portal_scope="CUSTOMER")
    mine = api_client.get("/api/v1/campaign-orders/mine").json()
    customer_order = next(row for row in mine if row["order_id"] == order_id)
    assert customer_order["payment_status"] == "VERIFIED"
    assert customer_order["payment_verified_at"]
    assert customer_order["hold_status"] == "CONFIRMED"
    assert api_client.get("/api/v1/bookings/mine").json()[0]["status"] == "Confirmed"
    app.dependency_overrides.pop(get_current_active_user, None)


def test_api_public_endpoint_checkpoints(api_client):
    """Public routes return their expected healthy, data, docs, or not-found state."""
    cases = [
        ("GET", "/api/v1/health", 200),
        ("GET", "/api/v1/ready", 200),
        ("GET", "/api/v1/portals/directory", 200),
        ("GET", "/api/v1/inventory?limit=3", 200),
        ("GET", "/api/v1/map/pins", 200),
        ("GET", "/api/v1/map/status", 200),
        ("GET", "/api/v1/inventory/forecast", 200),
        ("GET", "/api/v1/qr/not-a-real-qr-token", 404),
        ("GET", "/api/v1/reviews", 200),
        ("GET", "/api/v1/openapi.json", 200),
        ("GET", "/api/v1/docs", 200),
        ("GET", "/docs/oauth2-redirect", 200),
        ("GET", "/redoc", 200),
        ("GET", "/metrics", 200),
        ("GET", "/", 200),
    ]
    for method, path, expected in cases:
        response = api_client.request(method, path)
        assert response.status_code == expected, f"{method} {path}: {response.status_code} {response.text[:240]}"
        assert response.headers.get("x-request-id"), f"{method} {path}: request ID missing"
        if path.startswith("/api/v1/inventory?"):
            payload = response.json()
            assert payload["total"] == 156
            assert len(payload["items"]) == 3
            assert {"id", "title", "area", "format_code", "width_ft", "height_ft", "display_cost_pm"} <= payload["items"][0].keys()

    assert api_client.get("/api/v1/inventory?min_price=200000&max_price=100000").status_code == 422
    assert api_client.get("/api/v1/inventory?start_date=2027-01-01").status_code == 422


def test_public_general_enquiry_is_saved_without_an_asset_code(api_client):
    response = api_client.post("/api/v1/enquiries", json={
        "contact_name": "Test Advertiser",
        "contact_email": "public-enquiry@example.com",
        "contact_phone": "+919876543210",
        "company_name": "Test Company",
        "message": "Campaign planning: Need an OOH plan in Pune.",
    })

    assert response.status_code == 201, response.text
    enquiry = response.json()
    assert enquiry["asset_code"] is None
    assert enquiry["status"] == "New Enquiry"
    assert enquiry["contact_email"] == "public-enquiry@example.com"


def test_technical_issue_notifies_owner_and_developer(api_client):
    with api_client.test_session_factory() as session:
        session.add_all([
            User(id=911, email="issue-customer@example.test", password_hash="test", full_name="Issue Customer"),
            User(id=912, email="issue-owner@example.test", password_hash="test", full_name="Issue Owner"),
            User(id=913, email="issue-developer@example.test", password_hash="test", full_name="Issue Developer"),
            User(id=914, email="issue-sales@example.test", password_hash="test", full_name="Sales User"),
        ])
        roles = [Role(name=name, description=name) for name in ("customer", "owner", "developer", "sales_manager")]
        session.add_all(roles)
        session.flush()
        role_ids = {role.name: role.id for role in roles}
        session.add_all([
            UserRole(user_id=912, role_id=role_ids["owner"]),
            UserRole(user_id=913, role_id=role_ids["developer"]),
            UserRole(user_id=914, role_id=role_ids["sales_manager"]),
        ])
        session.commit()

    identity = {"sub": "911", "role": "customer", "portal_scope": "CUSTOMER"}
    app.dependency_overrides[get_current_active_user] = lambda: identity
    created = api_client.post("/api/v1/developer/issues", json={
        "title": "Customer portal notification problem",
        "description": "The payment update does not show in the customer workspace after submitting a valid reference.",
        "severity": "high", "page_url": "/customer-portal", "trace_id": "trace-test-911",
    })
    assert created.status_code == 201, created.text
    with api_client.test_session_factory() as session:
        assert session.query(DeveloperIssue).count() == 1
        assert session.query(Notification).count() == 2

    for user_id, expected_role in ((912, "owner"), (913, "developer")):
        identity.update(sub=str(user_id), role=expected_role, portal_scope="STAFF")
        inbox = api_client.get("/api/v1/notifications/mine")
        assert inbox.status_code == 200, inbox.text
        assert inbox.json()["unread_count"] == 1
        assert inbox.json()["items"][0]["event_type"] == "technical_issue"
        read = api_client.patch(f"/api/v1/notifications/mine/{inbox.json()['items'][0]['id']}/read")
        assert read.status_code == 200 and read.json()["is_read"] is True
    identity.update(sub="914", role="sales_manager", portal_scope="STAFF")
    assert api_client.get("/api/v1/notifications/mine").json()["unread_count"] == 0
    app.dependency_overrides.pop(get_current_active_user, None)


def test_api_authenticated_endpoint_checkpoints_reject_anonymous_calls(api_client):
    """Every protected operation returns 401 before it can read or change business data."""
    start = dt.date.today() + dt.timedelta(days=14)
    end = start + dt.timedelta(days=30)
    json_headers = {"content-type": "application/json"}
    cases = [
        ("POST", "/api/v1/automation/run-cycle", None, None),
        ("POST", "/api/v1/bookings/holds", {"asset_id": "DA-PUN-001", "start_date": start.isoformat(), "end_date": end.isoformat()}, None),
        ("GET", "/api/v1/bookings/mine", None, None),
        ("POST", "/api/v1/bookings/BKG-NOT-REAL/status?status=Confirmed", None, None),
        ("POST", "/api/v1/campaign-orders", {"items": [{"asset_id": "DA-PUN-001"}], "start_date": start.isoformat(), "end_date": end.isoformat(), "idempotency_key": "endpoint-checkpoint-0001"}, None),
        ("GET", "/api/v1/campaign-orders/mine", None, None),
        ("GET", "/api/v1/campaign-orders", None, None),
        ("GET", "/api/v1/campaign-orders/payment-review", None, None),
        ("POST", "/api/v1/campaign-orders/COR-NOT-REAL/checkout", {"payment_method": "CASH"}, None),
        ("PATCH", "/api/v1/campaign-orders/COR-NOT-REAL/payment-review", {"decision": "VERIFIED"}, None),
        ("PATCH", "/api/v1/campaign-orders/COR-NOT-REAL/status", {"status": "IN_REVIEW"}, None),
        ("POST", "/api/v1/pricing/calculate", {"items": [{"asset_id": "DA-PUN-001"}]}, None),
        ("POST", "/api/v1/pricing/estimate", {"items": [{"asset_id": "DA-PUN-001"}]}, None),
        ("GET", "/api/v1/owner/vendors/pending", None, None),
        ("PATCH", "/api/v1/owner/vendors/999999/decision", {"decision": "Rejected"}, None),
        ("GET", "/api/v1/owner/media-assets/pending", None, None),
        ("PATCH", "/api/v1/owner/media-assets/999999/decision", {"decision": "Rejected"}, None),
        ("GET", "/api/v1/owner/dashboard", None, None),
        ("GET", "/api/v1/owner/monitoring", None, None),
        ("GET", "/api/v1/owner/area-sales", None, None),
        ("GET", "/api/v1/staff/workspace", None, None),
        ("POST", "/api/v1/uploads/presign", {"filename": "proof.jpg", "size_bytes": 1024, "content_type": "image/jpeg", "purpose": "proof_of_display"}, None),
        ("GET", "/api/v1/vendor/dashboard", None, None),
        ("GET", "/api/v1/vendor/assets", None, None),
        ("POST", "/api/v1/vendor/assets", {"title": "FC Road test placement", "area": "FC Road", "format_type": "FL", "width_ft": 40, "height_ft": 20, "monthly_rate_inr": 180000, "latitude": 18.56, "longitude": 73.77}, None),
        ("POST", "/api/v1/vendor/assets/999999/availability", {"available_from": start.isoformat(), "status": "Available"}, None),
        ("POST", "/api/v1/vendor/bookings/BKG-NOT-REAL/proof", {"object_key": "uploads/ABCDEFGHIJKLMNOPQRST.jpg"}, None),
    ]
    for method, path, body, _ in cases:
        response = api_client.request(method, path, json=body, headers=json_headers if body is not None else None)
        assert response.status_code == 401, f"{method} {path}: expected anonymous 401, got {response.status_code}: {response.text[:240]}"
        assert response.headers.get("www-authenticate") == "Bearer", f"{method} {path}: bearer challenge missing"


def test_api_auth_endpoint_checkpoints(api_client):
    """Auth routes validate input, avoid account disclosure, and allow idempotent logout."""
    cases = [
        ("POST", "/api/v1/auth/login", {"portal": "customer", "email": "missing@dreamsadverstings.in", "password": "not-a-real-password"}, 401),
        ("POST", "/api/v1/auth/register", {}, 422),
        ("POST", "/api/v1/auth/otp/request", {"portal": "customer", "email": "missing@dreamsadverstings.in", "purpose": "login"}, 202),
        ("POST", "/api/v1/auth/otp/verify", {"email": "missing@dreamsadverstings.in", "code": "000000", "purpose": "registration"}, 401),
        ("POST", "/api/v1/auth/refresh", {}, 401),
        ("POST", "/api/v1/auth/logout", {}, 204),
    ]
    for method, path, body, expected in cases:
        response = api_client.request(method, path, json=body)
        assert response.status_code == expected, f"{method} {path}: expected {expected}, got {response.status_code}: {response.text[:240]}"


def test_api_endpoint_checkpoint_table_covers_registered_versioned_routes(api_client):
    """The OpenAPI contract contains every registered API route checkpoint."""
    openapi = api_client.get("/api/v1/openapi.json").json()
    operations = {
        (method.upper(), path)
        for path, methods in openapi["paths"].items()
        for method in methods
        if method.lower() in {"get", "post", "put", "patch", "delete"}
    }
    assert len(operations) >= 34
    expected = {
        ("GET", "/api/v1/health"),
        ("GET", "/api/v1/inventory"),
        ("POST", "/api/v1/campaign-orders"),
        ("POST", "/api/v1/pricing/estimate"),
        ("GET", "/api/v1/owner/dashboard"),
        ("GET", "/api/v1/staff/workspace"),
        ("POST", "/api/v1/vendor/assets"),
        ("POST", "/api/v1/auth/login"),
    }
    assert expected <= operations


def test_payment_review_keeps_dates_reserved_and_never_confirms_a_lapsed_hold(api_client):
    """Submitting payment extends the hold for finance review; a lapsed hold cannot be verified."""
    _seed_live_checkout_inventory(api_client)
    identity = {"sub": "901", "role": "customer", "portal_scope": "CUSTOMER"}
    app.dependency_overrides[get_current_active_user] = lambda: identity
    start = dt.date.today() + dt.timedelta(days=21)
    end = start + dt.timedelta(days=30)
    created = api_client.post("/api/v1/campaign-orders", json={
        "items": [{"asset_id": "DA-PUN-001"}], "start_date": start.isoformat(),
        "end_date": end.isoformat(), "idempotency_key": "review-hold-0000001",
    })
    assert created.status_code == 201, created.text
    order_id = created.json()["order"]["order_id"]
    identity.update(sub="903", role="sales_manager", portal_scope="STAFF")
    assert api_client.patch(f"/api/v1/campaign-orders/{order_id}/status", json={"status": "IN_REVIEW"}).status_code == 200
    assert api_client.patch(f"/api/v1/campaign-orders/{order_id}/status", json={
        "status": "QUOTATION_SENT", "final_total_inr": created.json()["order"]["total_inr"]}).status_code == 200
    identity.update(sub="901", role="customer", portal_scope="CUSTOMER")
    assert api_client.post(f"/api/v1/campaign-orders/{order_id}/hold", json={}).status_code == 200
    submitted = api_client.post(f"/api/v1/campaign-orders/{order_id}/checkout",
                                json={"payment_method": "BANK_TRANSFER", "payment_reference": "UTR998877"})
    assert submitted.status_code == 200, submitted.text

    with api_client.test_session_factory() as session:
        booking = session.query(Booking).one()
        assert booking.status == "Payment Pending"
        # The review window, not the 15-minute reservation, now protects the dates.
        assert booking.hold_expires_at > dt.datetime.utcnow() + dt.timedelta(hours=1)
        # Simulate the review window lapsing (worker cancels the stale hold).
        booking.hold_expires_at = dt.datetime.utcnow() - dt.timedelta(minutes=1)
        booking.status = "Cancelled"
        session.commit()

    identity.update(sub="902", role="finance_manager", portal_scope="STAFF")
    refused = api_client.patch(f"/api/v1/campaign-orders/{order_id}/payment-review", json={"decision": "VERIFIED"})
    assert refused.status_code == 409, refused.text
    with api_client.test_session_factory() as session:
        assert session.query(Booking).one().status == "Cancelled"
    rejected = api_client.patch(f"/api/v1/campaign-orders/{order_id}/payment-review",
                                json={"decision": "REJECTED", "note": "Hold lapsed; please reserve again."})
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "QUOTATION_SENT"
    app.dependency_overrides.pop(get_current_active_user, None)


def test_qr_scan_returns_the_placement_fields_the_scan_page_renders(api_client):
    """/scan/[code] reads title, location, size and rate from the top level of GET /qr/{code}."""
    response = api_client.get("/api/v1/qr/DA-PUN-001")
    assert response.status_code == 200, response.text
    body = response.json()
    for key in ("id", "title", "area", "city", "width_ft", "height_ft", "display_cost_pm",
                "booking_status", "available_from", "can_request_booking", "booking_note"):
        assert key in body, key
    assert body["id"] == "DA-PUN-001"
    assert body["can_request_booking"] is True
    assert "scan_event" not in body and "scanner_ip" not in str(body)
