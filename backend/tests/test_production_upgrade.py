import datetime
import pytest
from app.core.security import ROLE_PERMISSIONS, STAFF_ROLES, check_permission, hash_password
from app.main import MarketplacePlatformKernel
from app.workers.automation_tasks import ProductionAutomationWorker


@pytest.fixture
def kernel():
    return MarketplacePlatformKernel()


def test_prod_01_single_owner_invariant(kernel):
    owner = kernel.staff_service.bootstrap_master_owner("owner@dreamsadverstings.in", "OwnerSecret#2026", "Master Owner")
    assert owner["role"] == "owner"
    with pytest.raises(ValueError, match="SINGLE_OWNER_VIOLATION"):
        kernel.staff_service.bootstrap_master_owner("owner2@dreamsadverstings.in", "OwnerSecret#2026", "Second Owner")
    with pytest.raises(ValueError, match="SINGLE_OWNER_VIOLATION"):
        kernel.staff_service.add_employee(owner, "fakeowner@dreamsadverstings.in", "Pass#1234", "Fake Owner", "owner", "Exec")


def test_prod_02_11_role_staff_permissions(kernel):
    owner = kernel.staff_service.bootstrap_master_owner("owner@dreamsadverstings.in", "OwnerSecret#2026", "Master Owner")
    fin = kernel.staff_service.add_employee(owner, "fin@dreamsadverstings.in", "FinPass#2026", "Finance Mgr", "finance_manager", "Finance")
    sales = kernel.staff_service.add_employee(owner, "sales@dreamsadverstings.in", "SalesPass#2026", "Sales Exec", "sales_executive", "Sales")
    inv = kernel.staff_service.add_employee(owner, "inv@dreamsadverstings.in", "InvPass#2026", "Inventory Mgr", "inventory_manager", "Ops")

    with pytest.raises(PermissionError):
        kernel.gst_service.update_company_config(fin, {"gstin": "27FAKEGSTIN1234"})

    assert check_permission(sales["role"], "owner:financial_reports") is False
    assert check_permission(inv["role"], "manage:payments") is False
    assert check_permission(fin["role"], "manage:payments") is True
    assert check_permission(owner["role"], "owner:gst_config") is True


def test_prod_03_led_slot_capacity_partial_booking(kernel):
    led_asset = next(a for a in kernel.inventory if a["id"] == "DA-PUN-086")
    start = datetime.date(2026, 12, 1)
    end = datetime.date(2026, 12, 31)

    kernel.booking_engine.place_booking_hold("BKG-LED-1", led_asset, "CUST-1", start, end, 600000.0, slots_requested=2)
    cap = kernel.booking_engine.led_engine.get_capacity_for_dates(led_asset["id"], start, end)
    assert cap["booked_slots"] == 2
    assert cap["available_slots"] == 10
    assert cap["is_bookable"] is True

    with pytest.raises(ValueError, match="LED_CAPACITY_EXCEEDED"):
        kernel.booking_engine.place_booking_hold("BKG-LED-FAIL", led_asset, "CUST-2", start, end, 3300000.0, slots_requested=11)


def test_prod_04_maintenance_block_prevents_booking(kernel):
    asset = kernel.inventory[0]
    start = datetime.date(2027, 1, 10)
    end = datetime.date(2027, 1, 20)
    kernel.booking_engine.add_maintenance_block(asset["id"], start, end, "Structural Wind-Load Inspection")
    avail = kernel.booking_engine.check_asset_availability(asset, start, end)
    assert avail["available"] is False


def test_prod_05_indian_gst_cgst_sgst_vs_igst(kernel):
    items = [
        {"service_key": "static_hoarding", "amount_inr": 100000.0},
        {"service_key": "printing_mounting", "amount_inr": 10000.0},
    ]
    intra = kernel.gst_service.calculate_gst_line_items(items, place_of_supply_state_code="27", discount_inr=0.0)
    assert intra["cgst_amount"] == 9600.0
    assert intra["sgst_amount"] == 9600.0
    assert intra["igst_amount"] == 0.0
    assert intra["grand_total"] == 129200.0

    inter = kernel.gst_service.calculate_gst_line_items(items, place_of_supply_state_code="29")
    assert inter["igst_amount"] == 19200.0


def test_prod_06_atomic_fy_invoice_and_immutability(kernel):
    cust = {"id": "CUST-1", "full_name": "Pune Brand Pvt Ltd", "gstin": "27AAACB1234F1Z2"}
    tax = kernel.gst_service.calculate_gst_line_items([{"service_key": "static_hoarding", "amount_inr": 140000.0}])
    inv1 = kernel.gst_service.issue_document("GST Tax Invoice", cust, "BKG-1", tax, payment_ref="pay_1")
    inv2 = kernel.gst_service.issue_document("GST Tax Invoice", cust, "BKG-2", tax, payment_ref="pay_2")
    assert inv1["document_number"] == "DA/2026-27/INV/0001"
    assert inv2["document_number"] == "DA/2026-27/INV/0002"
    with pytest.raises(PermissionError, match="IMMUTABLE_GST_DOCUMENT"):
        kernel.gst_service.modify_or_delete_invoice(inv1["document_number"], {"role": "finance_manager"})


def test_gst_inclusive_tax_and_discount_spread_are_cent_exact(kernel):
    inclusive = kernel.gst_service.calculate_gst_line_items(
        [{"service_key": "static_hoarding", "amount_inr": 1180}], tax_inclusive=True
    )
    assert inclusive["taxable_value"] == 1000.0
    assert inclusive["total_tax"] == 180.0
    assert inclusive["grand_total"] == 1180.0

    discounted = kernel.gst_service.calculate_gst_line_items(
        [
            {"service_key": "static_hoarding", "amount_inr": 100},
            {"service_key": "static_hoarding", "amount_inr": 200},
        ],
        discount_inr=120,
    )
    assert [line["taxable_value"] for line in discounted["lines"]] == [0.0, 180.0]
    assert discounted["grand_total"] == 212.4

    with pytest.raises(ValueError, match="Discount cannot exceed"):
        kernel.gst_service.calculate_gst_line_items(
            [{"service_key": "static_hoarding", "amount_inr": 10}], discount_inr=10.01
        )


def test_rbac_matrix_keeps_all_roles_within_their_privilege_boundaries():
    assert len(STAFF_ROLES) == 11
    assert all(role in ROLE_PERMISSIONS for role in STAFF_ROLES)
    for role in STAFF_ROLES:
        assert check_permission(role, "owner:gst_config") is (role == "owner")
        assert check_permission(role, "developer:dashboard") is (role == "owner")

    assert check_permission("developer", "developer:dashboard") is True
    assert check_permission("developer", "manage:payments") is False
    assert check_permission("vendor", "vendor:inventory:create") is True
    assert check_permission("vendor", "customer:payments:own") is False
    assert check_permission("customer", "customer:campaigns:own") is True
    assert check_permission("customer", "vendor:inventory:own") is False


def test_qr_resolution_rejects_bad_signatures_and_expired_compliance(kernel):
    asset = kernel.inventory[0]
    metadata = kernel.qr_service.generate_asset_qr_metadata(asset)
    resolved = kernel.qr_service.resolve_scanned_qr(metadata["qr_token"], kernel.inventory)
    assert resolved["asset"]["id"] == asset["id"]

    invalid_token = f"{metadata['qr_token'][:-1]}{'0' if metadata['qr_token'][-1] != '0' else '1'}"
    with pytest.raises(PermissionError, match="QR signature is invalid"):
        kernel.qr_service.resolve_scanned_qr(invalid_token, kernel.inventory)

    expired_asset = {**asset, "municipal_permit_expires_at": (datetime.date.today() - datetime.timedelta(days=1)).isoformat()}
    with pytest.raises(PermissionError, match="permit or certificate expired"):
        kernel.qr_service.resolve_scanned_qr(metadata["qr_token"], [expired_asset])


def test_prod_07_partial_payments_and_failed_receipt_guard(kernel):
    b_id = "BKG-PARTIAL-1"
    o1 = kernel.payment_service.create_order(b_id, 100000.0, "CUST-1", total_booking_payable=250000.0, partial=True)
    sig1 = kernel.payment_service.generate_payment_signature(o1["order_id"], "pay_p1")
    res1 = kernel.payment_service.verify_payment(o1["order_id"], "pay_p1", sig1)
    assert res1["outstanding_balance_inr"] == 150000.0
    assert res1["reconciliation_status"] == "Partially Paid"

    o2 = kernel.payment_service.create_order(b_id, 150000.0, "CUST-1", total_booking_payable=250000.0, partial=True)
    fail = kernel.payment_service.record_failed_payment(o2["order_id"], "pay_fail_1", "Insufficient funds")
    assert fail["receipt_allowed"] is False


def test_payment_amounts_are_cent_exact_and_cannot_overbook(kernel):
    service = kernel.payment_service
    order = service.create_order("BKG-EXACT", 0.1 + 0.2, "CUST-1", total_booking_payable=1.0, partial=True)
    assert order["amount_paise"] == 30
    assert order["amount_inr"] == 0.3
    with pytest.raises(ValueError, match="unreserved booking balance"):
        service.create_order("BKG-EXACT", 0.71, "CUST-1", total_booking_payable=1.0, partial=True)


def test_refunds_cannot_exceed_verified_payment(kernel):
    service = kernel.payment_service
    order = service.create_order("BKG-REFUND", 100.01, "CUST-1", total_booking_payable=100.01)
    signature = service.generate_payment_signature(order["order_id"], "pay_refund")
    service.verify_payment(order["order_id"], "pay_refund", signature)
    service.initiate_refund("pay_refund", 60, "partial return")
    with pytest.raises(ValueError, match="unrefunded verified payment balance"):
        service.initiate_refund("pay_refund", 40.02, "over-refund")
    second = service.initiate_refund("pay_refund", 40.01, "remaining balance")
    assert second["amount_inr"] == 40.01


def test_prod_08_qr_scan_and_completed_order_review(kernel):
    qr_res = kernel.scan_qr_and_book_banner(
        qr_token_or_asset_id="DA-QR-DA-PUN-001",
        customer_id="CUST-QR-02",
        start_date=datetime.date(2026, 12, 1),
        end_date=datetime.date(2026, 12, 31),
        duration_months=1,
    )
    qr_bkg_id = qr_res["booking"]["id"]
    with pytest.raises(ValueError, match="ORDER_NOT_COMPLETED_FOR_REVIEW"):
        kernel.submit_order_review(qr_bkg_id, "CUST-QR-02", "Vikram", 5, 5, 5, "Title", "Comment")

    asset_001 = qr_res["qr_resolution"]["asset"]
    kernel.booking_engine.transition_status(qr_bkg_id, "Confirmed", "CUST-QR-02", asset=asset_001)
    kernel.booking_engine.transition_status(qr_bkg_id, "In Execution", "STAFF-OPS-01", asset=asset_001)
    kernel.booking_engine.transition_status(qr_bkg_id, "Completed", "STAFF-OPS-01", asset=asset_001)

    rev = kernel.submit_order_review(qr_bkg_id, "CUST-QR-02", "Vikram", 5, 5, 5, "Great", "Completed!")
    assert rev["verified_completed_order"] is True


def test_prod_09_map_3color_and_multi_portal_auth(kernel):
    summary = kernel.analytics_service.get_map_3color_summary()
    assert summary["counts"]["red"] + summary["counts"]["orange"] + summary["counts"]["green"] + summary["counts"]["gray"] == 156
    assert summary["counts"]["red"] == 0  # No confirmed booking is seeded as live inventory state.
    assert kernel.analytics_service.get_period_sales_metrics("year")["gross_revenue_inr"] == 0

    kernel.portal_auth_service.portal_accounts["admin:owner@example.test"] = {
        "user_id": "test-owner",
        "portal": "admin",
        "role": "owner",
        "email": "owner@example.test",
        "password_hash": hash_password("test-only-owner-password"),
        "full_name": "Test Owner",
        "two_factor_pin": "654321",
    }
    o_sess = kernel.portal_auth_service.authenticate_portal(
        "admin", "owner@example.test", "test-only-owner-password", two_factor_pin="654321"
    )
    assert o_sess["role"] == "owner"

    worker = ProductionAutomationWorker(kernel)
    digest = worker.generate_daily_owner_digest()
    assert digest["total_inventory"] == 156


def test_outdoor_media_uses_sac_998366_not_internet_advertising(kernel):
    """Hoardings/billboards and DOOH screens are 'sale of other advertising space' (SAC 998366).

    SAC 998365 is 'sale of Internet advertising space' and must never be printed on an
    outdoor-media tax document.
    """
    catalog = kernel.gst_service.hsn_sac_catalog
    assert catalog["static_hoarding"]["sac_code"] == "998366"
    assert catalog["dooh_led"]["sac_code"] == "998366"
    assert all(entry["sac_code"] != "998365" for entry in catalog.values())
    lines = kernel.gst_service.calculate_gst_line_items(
        [{"service_key": "static_hoarding", "amount_inr": 50000.0}], place_of_supply_state_code="27"
    )
    assert [line["sac_code"] for line in lines["lines"]] == ["998366"]


def test_gstin_registration_validation_uses_format_state_code_and_checksum():
    """GSTIN is optional at signup, but a supplied value must be a real-format GSTIN."""
    from pydantic import ValidationError

    from app.api.auth import RegisterRequest
    from app.services.gst_billing_service import normalize_gstin

    assert normalize_gstin("") == ""
    assert normalize_gstin(" 27aapfu0939f1zv ") == "27AAPFU0939F1ZV"
    for bad in ("27FAKEGSTIN1234", "27AAPFU0939F1ZX", "99AAPFU0939F1ZV", "27AAPFU0939F1Z"):
        with pytest.raises(ValueError):
            normalize_gstin(bad)
    base = {"portal": "vendor", "email": "gst-vendor@example.com", "password": "VendorSecret#2026",
            "full_name": "GST Vendor", "company": "GST Vendor Media", "phone": "+919876543210", "pmc_license": "PMC-1"}
    assert RegisterRequest(**base, gstin="27aapfu0939f1zv").gstin == "27AAPFU0939F1ZV"
    with pytest.raises(ValidationError):
        RegisterRequest(**base, gstin="27AAPFU0939F1ZX")


# ───────────────────────── durable ledger, payments, lifecycle and moderation (database-backed) ─────────────────────────
import hashlib  # noqa: E402
import hmac  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import threading  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.api.routes import app  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.dependencies import get_current_active_user  # noqa: E402
from app.db import get_db  # noqa: E402
from app.models.entities import (  # noqa: E402
    Area, Base, Booking, BookingStatusHistory, CampaignExecution, CampaignOrderRequest, City, CustomerProfile,
    DocumentSequence, Invoice, MediaAsset, MediaAvailability, MediaCategory, MediaPricing, Notification, Payment,
    ProofOfDisplay, Refund, User, VendorProfile, WebhookEvent,
)
from app.services import ledger_service, razorpay_gateway  # noqa: E402
from app.services.gst_billing_service import gstin_check_character  # noqa: E402
from app.workers import worker  # noqa: E402

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "sqlite://")
IS_POSTGRES = TEST_DATABASE_URL.startswith("postgresql")
KARNATAKA_GSTIN = "29AABCU9603R1Z" + gstin_check_character("29AABCU9603R1Z")


@pytest.fixture
def ledger_client(monkeypatch):
    """FastAPI client on a fresh schema: in-memory SQLite, or PostgreSQL when TEST_DATABASE_URL is set."""
    if IS_POSTGRES:
        engine = create_engine(TEST_DATABASE_URL)
        Base.metadata.drop_all(engine)
    else:
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    def override_get_db():
        session = sessions()
        try:
            yield session
        finally:
            session.close()

    identity = {"sub": "901", "role": "customer", "portal_scope": "CUSTOMER"}
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_active_user] = lambda: dict(identity)
    monkeypatch.setattr(worker, "SessionLocal", sessions)
    monkeypatch.setattr(settings, "COMPANY_GSTIN", "27AAPFU0939F1ZV")
    try:
        with TestClient(app) as client:
            client.sessions = sessions
            client.identity = identity
            client.engine = engine
            _seed_ledger_world(sessions)
            yield client
    finally:
        app.dependency_overrides.pop(get_current_active_user, None)
        app.dependency_overrides.pop(get_db, None)
        if IS_POSTGRES:
            Base.metadata.drop_all(engine)
        engine.dispose()


def _seed_ledger_world(sessions):
    """Customers 901 (Maharashtra, no GSTIN) and 905 (Karnataka GSTIN), finance 902, staff 903, vendor 904, two live placements."""
    with sessions() as session:
        session.add_all([
            User(id=901, email="ledger-customer@example.test", password_hash="x", full_name="Asha Kulkarni"),
            User(id=902, email="ledger-finance@example.test", password_hash="x", full_name="Finance Reviewer"),
            User(id=903, email="ledger-staff@example.test", password_hash="x", full_name="Staff Owner"),
            User(id=904, email="ledger-vendor@example.test", password_hash="x", full_name="Vendor Owner"),
            User(id=905, email="ledger-blr@example.test", password_hash="x", full_name="Ravi Rao"),
        ])
        session.flush()
        session.add_all([CustomerProfile(user_id=901, company_name="Pune Bakers LLP"),
                         CustomerProfile(user_id=905, company_name="Bengaluru Brands Pvt Ltd", gst_number=KARNATAKA_GSTIN)])
        vendor = VendorProfile(user_id=904, business_name="Ledger Media", verification_status="Approved")
        city = City(name="Pune", state="Maharashtra", is_active=True)
        category = MediaCategory(slug="ledger-outdoor", name="Ledger Outdoor", is_digital=False)
        session.add_all([vendor, city, category])
        session.flush()
        area = Area(city_id=city.id, name="FC Road", center_lat=18.526, center_lng=73.842)
        session.add(area)
        session.flush()
        for code in ("DA-PUN-001", "DA-PUN-002", "VND-PUN-0001"):  # VND-PUN-0001 exists only in the database
            asset = MediaAsset(asset_code=code, vendor_id=vendor.id, city_id=city.id, area_id=area.id, category_id=category.id,
                               title=f"Live {code}", format_type="FL", is_digital=False, width_ft=20, height_ft=20, quantity=1,
                               area_sqft=400, latitude=18.526, longitude=73.842, verification_status="Approved", is_demo_data=False)
            session.add(asset)
            session.flush()
            session.add_all([
                MediaPricing(asset_id=asset.id, display_cost_monthly=140000, installation_charge=1600, printing_charge=4800,
                             production_charge=0, min_booking_days=30, currency="INR"),
                MediaAvailability(asset_id=asset.id, available_from=datetime.date.today(), available_to=None,
                                  is_immediate=True, status="Available"),
            ])
        session.commit()


def _as(client, sub: str, role: str, scope: str):
    client.identity.update(sub=sub, role=role, portal_scope=scope)


def _quoted_order_with_hold(client, key: str, customer: str = "901", assets=("DA-PUN-001",), days_out: int = 21):
    _as(client, customer, "customer", "CUSTOMER")
    start = datetime.date.today() + datetime.timedelta(days=days_out)
    created = client.post("/api/v1/campaign-orders", json={
        "items": [{"asset_id": code} for code in assets], "start_date": start.isoformat(),
        "end_date": (start + datetime.timedelta(days=30)).isoformat(), "idempotency_key": key})
    assert created.status_code == 201, created.text
    order = created.json()["order"]
    _as(client, "903", "sales_manager", "STAFF")
    assert client.patch(f"/api/v1/campaign-orders/{order['order_id']}/status", json={"status": "IN_REVIEW"}).status_code == 200
    quoted = client.patch(f"/api/v1/campaign-orders/{order['order_id']}/status",
                          json={"status": "QUOTATION_SENT", "final_total_inr": order["total_inr"]})
    assert quoted.status_code == 200, quoted.text
    _as(client, customer, "customer", "CUSTOMER")
    hold = client.post(f"/api/v1/campaign-orders/{order['order_id']}/hold", json={})
    assert hold.status_code == 200 and hold.json()["hold_status"] == "ACTIVE", hold.text
    return order


def _pay_offline_and_verify(client, order_id: str, customer: str = "901"):
    _as(client, customer, "customer", "CUSTOMER")
    submitted = client.post(f"/api/v1/campaign-orders/{order_id}/checkout",
                            json={"payment_method": "BANK_TRANSFER", "payment_reference": "NEFT/2026/0001"})
    assert submitted.status_code == 200, submitted.text
    _as(client, "902", "finance_manager", "STAFF")
    verified = client.patch(f"/api/v1/campaign-orders/{order_id}/payment-review", json={"decision": "VERIFIED", "note": "Matched"})
    assert verified.status_code == 200, verified.text
    return verified.json()


def test_offline_verification_writes_payments_invoices_and_owner_revenue(ledger_client):
    order = _quoted_order_with_hold(ledger_client, "ledger-offline-000001", assets=("DA-PUN-001", "DA-PUN-002"))
    result = _pay_offline_and_verify(ledger_client, order["order_id"])
    assert result["payment_status"] == "VERIFIED" and result["hold_status"] == "CONFIRMED"
    invoices = result["invoices"]
    fy_label, fy_short = ledger_service.financial_year(ledger_service.today_ist())
    assert [row["invoice_number"] for row in invoices] == [f"DA/{fy_short}/INV00001", f"DA/{fy_short}/INV00002"]
    assert all(len(row["invoice_number"]) <= 16 for row in invoices)  # GST Rule 46
    assert {row["financial_year"] for row in invoices} == {fy_label}
    assert all(row["supply_type"] == "Intra-State (CGST+SGST)" and row["igst_amount_inr"] == 0 for row in invoices)
    total = sum(row["total_amount_inr"] for row in invoices)
    assert round(total, 2) == round(float(order["total_inr"]), 2)
    for row in invoices:  # paise-exact reconciliation of every invoice
        assert round(row["taxable_amount_inr"] + row["cgst_amount_inr"] + row["sgst_amount_inr"], 2) == row["total_amount_inr"]
    with ledger_client.sessions() as session:
        payments = session.scalars(select(Payment)).all()
        assert len(payments) == 2 and {p.status for p in payments} == {"Verified"} and {p.payment_method for p in payments} == {"BANK_TRANSFER"}
        assert {b.status for b in session.scalars(select(Booking)).all()} == {"Confirmed"}
        history = [h.to_status for h in session.scalars(select(BookingStatusHistory).order_by(BookingStatusHistory.id)).all()]
        assert history.count("Payment Pending") == 2 and history.count("Confirmed") == 2

    _as(ledger_client, "903", "owner", "ADMIN")
    sales = ledger_client.get("/api/v1/owner/dashboard").json()["sales"]
    assert sales["collected_gross_inr"] == pytest.approx(float(order["total_inr"]))
    assert sales["pending_receivables_inr"] == 0  # a verified campaign is no longer reported as unpaid
    assert sales["issued_invoice_gst_inr"] == pytest.approx(sum(r["cgst_amount_inr"] + r["sgst_amount_inr"] for r in invoices))
    today = datetime.date.today().isoformat()
    csv_text = ledger_client.get(f"/api/v1/owner/gst-register.csv?from_date={today}&to_date={today}").text
    assert csv_text.splitlines()[0].startswith("document_type,document_number")
    assert f"DA/{fy_short}/INV00001" in csv_text and "998366" in csv_text

    _as(ledger_client, "901", "customer", "CUSTOMER")
    mine = ledger_client.get("/api/v1/customer/invoices").json()
    assert len(mine) == 2
    detail = ledger_client.get(f"/api/v1/customer/invoices/{mine[0]['invoice_id']}").json()
    assert detail["supplier"]["gstin"] == "27AAPFU0939F1ZV" and detail["recipient"]["name"] == "Pune Bakers LLP"
    assert detail["place_of_supply"] == "27 – Maharashtra" and detail["recipient"]["state"] == "27 – Maharashtra"
    assert "Rule 46(e)" in detail["notes"]  # unregistered recipient, ≥ ₹50,000, no billing address on file
    with ledger_client.sessions() as session:
        session.scalar(select(CustomerProfile).where(CustomerProfile.user_id == 901)).billing_address = "12 FC Road, Pune 411004"
        session.commit()
    detail = ledger_client.get(f"/api/v1/customer/invoices/{mine[0]['invoice_id']}").json()
    assert detail["recipient"]["billing_address"] == "12 FC Road, Pune 411004" and detail["notes"] is None
    _as(ledger_client, "905", "customer", "CUSTOMER")
    assert ledger_client.get(f"/api/v1/customer/invoices/{mine[0]['invoice_id']}").status_code == 404  # tenant isolation


def test_registered_out_of_state_customer_is_invoiced_igst(ledger_client):
    order = _quoted_order_with_hold(ledger_client, "ledger-igst-00000001", customer="905")
    assert order["place_of_supply_state_code"] == "29" and order["supply_type"] == "Inter-State (IGST)"
    assert order["pricing"]["igst_amount"] > 0 and order["pricing"]["cgst_amount"] == 0
    invoice = _pay_offline_and_verify(ledger_client, order["order_id"], customer="905")["invoices"][0]
    assert invoice["cgst_amount_inr"] == invoice["sgst_amount_inr"] == 0
    assert invoice["igst_amount_inr"] > 0 and invoice["customer_gstin"] == KARNATAKA_GSTIN
    _as(ledger_client, "905", "customer", "CUSTOMER")
    detail = ledger_client.get(f"/api/v1/customer/invoices/{invoice['invoice_id']}").json()
    assert detail["place_of_supply"] == "29 – Karnataka" and detail["recipient"]["state"] == "29 – Karnataka"
    assert detail["notes"] is None  # registered recipient: no address warning
    _as(ledger_client, "903", "owner", "ADMIN")
    assert ledger_client.get("/api/v1/owner/dashboard").json()["sales"]["issued_invoice_gst_inr"] == pytest.approx(invoice["igst_amount_inr"])


class _FakeRazorpay:
    def __init__(self):
        self.orders, self.refunds = [], []
        outer = self

        class _Orders:
            def create(self, data):
                outer.orders.append(data)
                return {"id": f"order_Fake{len(outer.orders):04d}", "amount": data["amount"], "status": "created"}

        class _Payments:
            def refund(self, payment_id, data):
                outer.refunds.append((payment_id, data))
                return {"id": f"rfnd_Fake{len(outer.refunds):04d}", "status": "pending"}

        self.order, self.payment = _Orders(), _Payments()


@pytest.fixture
def razorpay_on(monkeypatch):
    fake = _FakeRazorpay()
    monkeypatch.setattr(settings, "RAZORPAY_KEY_ID", "rzp_test_key")
    monkeypatch.setattr(settings, "RAZORPAY_KEY_SECRET", "rzp_test_secret_value")
    monkeypatch.setattr(settings, "RAZORPAY_WEBHOOK_SECRET", "rzp_webhook_secret_value")
    monkeypatch.setattr(razorpay_gateway, "_client", lambda: fake)
    return fake


def _webhook(client, event: dict, event_id: str, secret: str = "rzp_webhook_secret_value"):
    raw = json.dumps(event, separators=(",", ":")).encode()
    signature = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return client.post("/api/v1/payments/razorpay/webhook", content=raw,
                       headers={"X-Razorpay-Signature": signature, "X-Razorpay-Event-Id": event_id, "Content-Type": "application/json"})


def _captured(razorpay_order_id: str, payment_id: str, amount_paise: int) -> dict:
    return {"event": "payment.captured", "payload": {"payment": {"entity": {
        "id": payment_id, "order_id": razorpay_order_id, "amount": amount_paise, "status": "captured"}}}}


def test_online_payment_checkout_signature_and_webhook_are_idempotent(ledger_client, razorpay_on):
    _as(ledger_client, "901", "customer", "CUSTOMER")
    assert ledger_client.get("/api/v1/payments/config").json()["online_payments_enabled"] is True
    order = _quoted_order_with_hold(ledger_client, "ledger-online-000001")
    created = ledger_client.post("/api/v1/payments/razorpay/orders", json={"order_id": order["order_id"]})
    assert created.status_code == 201, created.text
    rzp_order = created.json()["razorpay_order_id"]
    assert created.json()["amount_paise"] == razorpay_gateway.to_paise(order["total_inr"])
    again = ledger_client.post("/api/v1/payments/razorpay/orders", json={"order_id": order["order_id"]})
    assert again.json()["razorpay_order_id"] == rzp_order and len(razorpay_on.orders) == 1  # no second provider order

    forged = ledger_client.post("/api/v1/payments/razorpay/verify", json={
        "order_id": order["order_id"], "razorpay_order_id": rzp_order, "razorpay_payment_id": "pay_Forged0001",
        "razorpay_signature": "0" * 64})
    assert forged.status_code == 400
    signature = razorpay_gateway.checkout_signature(rzp_order, "pay_Real000001")
    verified = ledger_client.post("/api/v1/payments/razorpay/verify", json={
        "order_id": order["order_id"], "razorpay_order_id": rzp_order, "razorpay_payment_id": "pay_Real000001",
        "razorpay_signature": signature})
    assert verified.status_code == 200, verified.text
    assert verified.json()["outcome"] == "settled" and verified.json()["payment_status"] == "VERIFIED"
    assert len(verified.json()["invoices"]) == 1

    amount = razorpay_gateway.to_paise(order["total_inr"])
    bad_signature = _webhook(ledger_client, _captured(rzp_order, "pay_Real000001", amount), "evt_bad", secret="wrong")
    assert bad_signature.status_code == 400
    first = _webhook(ledger_client, _captured(rzp_order, "pay_Real000001", amount), "evt_0001")
    assert first.status_code == 200 and first.json()["outcome"] == "already_settled"
    replay = _webhook(ledger_client, _captured(rzp_order, "pay_Real000001", amount), "evt_0001")
    assert replay.json()["status"] == "duplicate"
    with ledger_client.sessions() as session:
        assert len(session.scalars(select(Payment)).all()) == 1
        assert len(session.scalars(select(Invoice)).all()) == 1
        assert [e.event_id for e in session.scalars(select(WebhookEvent)).all()] == ["evt_0001"]


def test_webhook_settles_without_browser_and_rejects_amount_mismatch(ledger_client, razorpay_on):
    order = _quoted_order_with_hold(ledger_client, "ledger-webhook-00001")
    rzp_order = ledger_client.post("/api/v1/payments/razorpay/orders", json={"order_id": order["order_id"]}).json()["razorpay_order_id"]
    amount = razorpay_gateway.to_paise(order["total_inr"])
    mismatch = _webhook(ledger_client, _captured(rzp_order, "pay_Short00001", amount - 100), "evt_short")
    assert mismatch.json()["status"] == "failed"
    settled = _webhook(ledger_client, {"event": "order.paid", "payload": {
        "order": {"entity": {"id": rzp_order}}, "payment": {"entity": {"id": "pay_Hook000001", "order_id": rzp_order, "amount": amount}}}},
        "evt_paid")
    assert settled.json()["outcome"] == "settled"
    duplicate_payment = _webhook(ledger_client, _captured(rzp_order, "pay_Second0001", amount), "evt_second")
    assert duplicate_payment.json()["outcome"] == "duplicate_payment"
    with ledger_client.sessions() as session:
        events = {e.event_id: e.status for e in session.scalars(select(WebhookEvent)).all()}
        assert events == {"evt_short": "Failed", "evt_paid": "Processed", "evt_second": "Processed"}
        order_row = session.scalar(select(CampaignOrderRequest).where(CampaignOrderRequest.order_id == order["order_id"]))
        assert order_row.razorpay_payment_id == "pay_Hook000001" and order_row.payment_status == "VERIFIED"


def test_capture_after_lapsed_and_resold_hold_goes_to_review_then_refund(ledger_client, razorpay_on):
    order = _quoted_order_with_hold(ledger_client, "ledger-lapsed-000001")
    rzp_order = ledger_client.post("/api/v1/payments/razorpay/orders", json={"order_id": order["order_id"]}).json()["razorpay_order_id"]
    with ledger_client.sessions() as session:  # the hold lapses and the worker cancels it; another customer books the dates
        for booking in session.scalars(select(Booking)).all():
            booking.hold_expires_at = datetime.datetime.utcnow() - datetime.timedelta(minutes=1)
        session.commit()
    assert worker.release_expired_booking_holds() == 1
    _quoted_order_with_hold(ledger_client, "ledger-lapsed-rival1", customer="905")
    outcome = _webhook(ledger_client, _captured(rzp_order, "pay_Late000001", razorpay_gateway.to_paise(order["total_inr"])), "evt_late")
    assert outcome.json()["outcome"] == "needs_review"
    _as(ledger_client, "902", "finance_manager", "STAFF")
    assert ledger_client.patch(f"/api/v1/campaign-orders/{order['order_id']}/payment-review", json={"decision": "REJECTED"}).status_code == 409
    refund = ledger_client.post("/api/v1/payments/refunds", json={"order_id": order["order_id"], "amount_inr": order["total_inr"],
                                                                  "reason": "Dates sold before payment arrived"})
    assert refund.status_code == 201 and refund.json()["provider"] == "razorpay", refund.text
    rzp_refund = razorpay_on.refunds[0]
    assert rzp_refund[0] == "pay_Late000001" and rzp_refund[1]["amount"] == razorpay_gateway.to_paise(order["total_inr"])
    processed = _webhook(ledger_client, {"event": "refund.processed", "payload": {"refund": {"entity": {"id": "rfnd_Fake0001"}}}}, "evt_rfnd")
    assert processed.json()["outcome"] == "refunds_updated"
    with ledger_client.sessions() as session:
        refund_row = session.scalars(select(Refund)).one()
        assert refund_row.status == "Processed" and refund_row.credit_note_number.endswith("CRN00001")
        order_row = session.scalar(select(CampaignOrderRequest).where(CampaignOrderRequest.order_id == order["order_id"]))
        assert order_row.status == "CANCELLED" and order_row.payment_status == "REJECTED"
        assert session.scalars(select(Invoice)).all() == []  # no tax invoice for a service that was never confirmed


def test_partial_refund_issues_credit_note_and_reduces_collected_revenue(ledger_client):
    order = _quoted_order_with_hold(ledger_client, "ledger-refund-000001")
    _pay_offline_and_verify(ledger_client, order["order_id"])
    _as(ledger_client, "902", "finance_manager", "STAFF")
    total = float(order["total_inr"])
    too_much = ledger_client.post("/api/v1/payments/refunds", json={"order_id": order["order_id"], "amount_inr": total + 1, "reason": "Too much"})
    assert too_much.status_code == 409
    keep_fee = round(total * 0.1, 2)
    requested = ledger_client.post("/api/v1/payments/refunds", json={
        "order_id": order["order_id"], "amount_inr": round(total - keep_fee, 2), "reason": "Customer cancelled; 10% fee retained",
        "cancel_bookings": True})
    assert requested.status_code == 201 and requested.json()["provider"] == "manual", requested.text
    refund_id = requested.json()["refunds"][0]["refund_id"]
    assert ledger_client.get("/api/v1/payments/refunds?status=Refund Pending").json()[0]["refund_id"] == refund_id
    done = ledger_client.patch(f"/api/v1/payments/refunds/{refund_id}", json={"status": "Processed", "provider_reference": "NEFT/RFND/9"})
    assert done.status_code == 200 and done.json()["credit_note_number"].endswith("CRN00001"), done.text
    assert ledger_client.patch(f"/api/v1/payments/refunds/{refund_id}", json={"status": "Failed"}).status_code == 409
    with ledger_client.sessions() as session:
        assert session.scalars(select(Booking)).one().status == "Refunded"
        assert session.scalar(select(CampaignOrderRequest)).status == "CANCELLED"
    _as(ledger_client, "903", "owner", "ADMIN")
    today = datetime.date.today().isoformat()
    register = ledger_client.get(f"/api/v1/owner/gst-register.csv?from_date={today}&to_date={today}").text
    assert "Credit Note" in register and ",-" in register


def test_refund_booking_choice_defaults_to_cancelling_only_full_refunds(ledger_client):
    """A partial goodwill credit must not stop a running campaign; a full refund cancels by default."""
    goodwill = _quoted_order_with_hold(ledger_client, "ledger-goodwill-0001")
    _pay_offline_and_verify(ledger_client, goodwill["order_id"])
    _as(ledger_client, "902", "finance_manager", "STAFF")
    partial = ledger_client.post("/api/v1/payments/refunds", json={
        "order_id": goodwill["order_id"], "amount_inr": 5000, "reason": "Flex replaced late; goodwill credit"})
    assert partial.status_code == 201, partial.text
    refund_id = partial.json()["refunds"][0]["refund_id"]
    assert ledger_client.patch(f"/api/v1/payments/refunds/{refund_id}", json={"status": "Processed"}).status_code == 200
    with ledger_client.sessions() as session:
        assert session.scalars(select(Booking)).one().status == "Confirmed"
        assert session.scalar(select(CampaignOrderRequest)).status == "PAYMENT_VERIFIED"

    # Explicitly keeping the campaign running holds even when the rest of the balance is refunded.
    rest = round(float(goodwill["total_inr"]) - 5000, 2)
    kept = ledger_client.post("/api/v1/payments/refunds", json={
        "order_id": goodwill["order_id"], "amount_inr": rest, "reason": "Complimentary campaign", "cancel_bookings": False})
    assert kept.status_code == 201, kept.text
    assert ledger_client.patch(f"/api/v1/payments/refunds/{kept.json()['refunds'][0]['refund_id']}",
                               json={"status": "Processed"}).status_code == 200
    with ledger_client.sessions() as session:
        assert session.scalars(select(Booking)).one().status == "Confirmed"
        assert session.scalar(select(CampaignOrderRequest)).status == "PAYMENT_VERIFIED"

    full = _quoted_order_with_hold(ledger_client, "ledger-fullrefund-01", assets=("DA-PUN-002",))
    _pay_offline_and_verify(ledger_client, full["order_id"])
    _as(ledger_client, "902", "finance_manager", "STAFF")
    whole = ledger_client.post("/api/v1/payments/refunds", json={
        "order_id": full["order_id"], "amount_inr": full["total_inr"], "reason": "Customer cancelled before mounting"})
    assert whole.status_code == 201, whole.text
    assert ledger_client.patch(f"/api/v1/payments/refunds/{whole.json()['refunds'][0]['refund_id']}",
                               json={"status": "Processed"}).status_code == 200
    with ledger_client.sessions() as session:
        order_row = session.scalar(select(CampaignOrderRequest).where(CampaignOrderRequest.order_id == full["order_id"]))
        statuses = {b.status for b in session.scalars(select(Booking)).all()}
        assert order_row.status == "CANCELLED"
        assert statuses == {"Confirmed", "Refunded"}  # goodwill order still running, fully refunded order closed


def test_booking_status_route_uses_database_bookings_and_lifecycle_worker(ledger_client):
    order = _quoted_order_with_hold(ledger_client, "ledger-lifecycle-001", days_out=0)
    _pay_offline_and_verify(ledger_client, order["order_id"])
    with ledger_client.sessions() as session:
        code = session.scalars(select(Booking)).one().booking_code
    _as(ledger_client, "903", "owner", "ADMIN")
    assert ledger_client.post("/api/v1/bookings/BKG-UNKNOWN/status?status=In%20Execution").status_code == 404
    assert ledger_client.post(f"/api/v1/bookings/{code}/status?status=Confirmed").status_code == 422
    assert ledger_client.post(f"/api/v1/bookings/{code}/status?status=Completed").status_code == 409  # must start first
    run = ledger_client.post("/api/v1/automation/run-cycle")
    assert run.status_code == 200 and run.json()["campaigns_started"] == 1, run.text
    with ledger_client.sessions() as session:
        booking = session.scalars(select(Booking)).one()
        assert booking.status == "In Execution"
        booking.end_date = datetime.date.today() + datetime.timedelta(days=7)
        session.commit()
    first = worker.advance_booking_lifecycle()
    second = worker.advance_booking_lifecycle()
    assert first["renewal_reminders"] == 1 and second["renewal_reminders"] == 0  # reminders never repeat
    with ledger_client.sessions() as session:
        booking = session.scalars(select(Booking)).one()
        booking.end_date = datetime.date.today() - datetime.timedelta(days=1)
        session.commit()
    assert worker.advance_booking_lifecycle()["campaigns_completed"] == 1
    with ledger_client.sessions() as session:
        assert session.scalars(select(Booking)).one().status == "Completed"
        assert session.scalar(select(Notification).where(Notification.event_type == "campaign_completed")) is not None


def test_expired_checkout_holds_are_released_not_left_awaiting(ledger_client):
    order = _quoted_order_with_hold(ledger_client, "ledger-reaper-000001")
    with ledger_client.sessions() as session:
        booking = session.scalars(select(Booking)).one()
        assert booking.status == "Awaiting Approval"
        booking.hold_expires_at = datetime.datetime.utcnow() - datetime.timedelta(seconds=1)
        session.commit()
    assert worker.release_expired_booking_holds() == 1
    with ledger_client.sessions() as session:
        assert session.scalars(select(Booking)).one().status == "Cancelled"
    assert order["order_id"].startswith("COR-")


def test_completed_booking_review_publishes_and_staff_can_hide_it(ledger_client):
    order = _quoted_order_with_hold(ledger_client, "ledger-review-000001")
    _pay_offline_and_verify(ledger_client, order["order_id"])
    with ledger_client.sessions() as session:
        booking = session.scalars(select(Booking)).one()
        code = booking.booking_code
    review = {"rating": 5, "visibility_rating": 4, "mounting_quality_rating": 5, "title": "Great corner",
              "comment": "Clear visibility from both directions and clean mounting."}
    _as(ledger_client, "901", "customer", "CUSTOMER")
    assert ledger_client.post(f"/api/v1/bookings/{code}/review", json=review).status_code == 409  # not completed yet
    with ledger_client.sessions() as session:
        session.scalars(select(Booking)).one().status = "Completed"
        session.commit()
    created = ledger_client.post(f"/api/v1/bookings/{code}/review", json=review)
    assert created.status_code == 201, created.text
    assert ledger_client.post(f"/api/v1/bookings/{code}/review", json=review).status_code == 409
    public = ledger_client.get("/api/v1/reviews").json()
    assert public["total_verified_reviews"] == 1 and public["reviews"][0]["customer_name"] == "Asha"
    assert public["reviews"][0]["area"] == "FC Road" and public["reviews"][0]["verified_completed_order"] is True
    _as(ledger_client, "904", "vendor", "VENDOR")
    ledger_client.identity["kyc_status"] = "APPROVED"
    review_id = created.json()["review_id"]
    assert ledger_client.patch(f"/api/v1/vendor/reviews/{review_id}/reply", json={"reply": "Thank you, Asha!"}).status_code == 200
    assert ledger_client.patch(f"/api/v1/vendor/reviews/{review_id}/reply", json={"reply": "Second reply"}).status_code == 409
    _as(ledger_client, "903", "customer_support", "STAFF")
    assert ledger_client.patch(f"/api/v1/owner/reviews/{review_id}", json={"status": "Hidden"}).status_code == 422
    assert ledger_client.patch(f"/api/v1/owner/reviews/{review_id}", json={"status": "Hidden", "note": "Contains a phone number"}).status_code == 200
    assert ledger_client.get("/api/v1/reviews").json()["total_verified_reviews"] == 0


def test_proof_of_display_review_queue(ledger_client):
    order = _quoted_order_with_hold(ledger_client, "ledger-proof-0000001")
    _pay_offline_and_verify(ledger_client, order["order_id"])
    with ledger_client.sessions() as session:
        booking = session.scalars(select(Booking)).one()
        vendor = session.scalar(select(VendorProfile))
        execution = CampaignExecution(booking_id=booking.id, vendor_id=vendor.id, execution_status="Proof Uploaded")
        session.add(execution)
        session.flush()
        session.add_all([ProofOfDisplay(execution_id=execution.id, photo_s3_url="uploads/a.jpg", admin_approved=False),
                         ProofOfDisplay(execution_id=execution.id, photo_s3_url="uploads/b.jpg", admin_approved=False)])
        session.commit()
    _as(ledger_client, "903", "campaign_manager", "STAFF")
    queue = ledger_client.get("/api/v1/owner/proofs").json()
    assert len(queue) == 2
    assert ledger_client.patch(f"/api/v1/owner/proofs/{queue[0]['proof_id']}/decision", json={"decision": "REJECTED"}).status_code == 422
    rejected = ledger_client.patch(f"/api/v1/owner/proofs/{queue[0]['proof_id']}/decision", json={"decision": "REJECTED", "note": "Blurred"})
    assert rejected.json()["execution_status"] == "Mounted"
    approved = ledger_client.patch(f"/api/v1/owner/proofs/{queue[1]['proof_id']}/decision", json={"decision": "APPROVED"})
    assert approved.json()["execution_status"] == "Admin Verified"
    assert ledger_client.get("/api/v1/owner/proofs").json() == []
    _as(ledger_client, "902", "finance_manager", "STAFF")
    assert ledger_client.get("/api/v1/owner/proofs").status_code == 403


def test_password_lockout_after_repeated_failures(ledger_client, monkeypatch):
    from app.core.security import hash_password as make_hash
    with ledger_client.sessions() as session:
        account = session.get(User, 901)
        account.password_hash = make_hash("CorrectHorse#2026")
        account.is_phone_verified = True
        account.email = "lockout-customer@example.com"  # email-validator rejects the reserved .test domain at login
        session.commit()
    attempt = {"email": "lockout-customer@example.com", "portal": "customer"}
    for _ in range(settings.LOGIN_MAX_FAILED_ATTEMPTS):
        assert ledger_client.post("/api/v1/auth/login", json={**attempt, "password": "wrong-password-1"}).status_code == 401
    locked = ledger_client.post("/api/v1/auth/login", json={**attempt, "password": "CorrectHorse#2026"})
    assert locked.status_code == 429 and int(locked.headers["Retry-After"]) > 0
    with ledger_client.sessions() as session:
        session.get(User, 901).locked_until = datetime.datetime.utcnow() - datetime.timedelta(seconds=1)
        session.commit()
    # the account has no customer role in this fixture, so a correct password now reaches the portal check (403), not the lock
    assert ledger_client.post("/api/v1/auth/login", json={**attempt, "password": "CorrectHorse#2026"}).status_code == 403
    with ledger_client.sessions() as session:
        assert session.get(User, 901).failed_login_attempts == 0 and session.get(User, 901).locked_until is None


def test_document_numbers_are_sequential_per_financial_year():
    assert ledger_service.financial_year(datetime.date(2027, 3, 31)) == ("2026-27", "2627")
    assert ledger_service.financial_year(datetime.date(2027, 4, 1)) == ("2027-28", "2728")
    split = ledger_service.split_inclusive_amount("118000.00", 0.18, "27")
    assert (split["taxable"], split["cgst"], split["sgst"], split["igst"]) == (100000, 9000, 9000, 0)


@pytest.mark.skipif(not IS_POSTGRES, reason="row-lock concurrency needs PostgreSQL (set TEST_DATABASE_URL)")
def test_concurrent_invoice_allocation_and_double_booking_on_postgres(ledger_client):
    sessions = ledger_client.sessions
    numbers, errors = [], []

    def allocate():
        try:
            with sessions() as session:
                number, _fy = ledger_service.allocate_document_number(session, "INV")
                session.commit()
                numbers.append(number)
        except Exception as exc:  # pragma: no cover - surfaced by the assertion below
            errors.append(exc)

    threads = [threading.Thread(target=allocate) for _ in range(16)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors and len(set(numbers)) == 16
    assert sorted(int(n[-5:]) for n in numbers) == list(range(1, 17))  # unique and gap-free under contention
    with sessions() as session:
        assert session.scalar(select(DocumentSequence.last_value)) == 16

    # two customers race for the same placement and dates: exactly one hold wins
    _as(ledger_client, "901", "customer", "CUSTOMER")
    start = (datetime.date.today() + datetime.timedelta(days=40)).isoformat()
    end = (datetime.date.today() + datetime.timedelta(days=70)).isoformat()
    results = []

    def hold(customer: str):
        with TestClient(app) as client:
            app.dependency_overrides[get_current_active_user] = lambda: {"sub": customer, "role": "customer", "portal_scope": "CUSTOMER"}
            results.append(client.post("/api/v1/bookings/holds", json={"asset_id": "DA-PUN-001", "start_date": start, "end_date": end}).status_code)

    racers = [threading.Thread(target=hold, args=(c,)) for c in ("901", "905", "901", "905")]
    for racer in racers:
        racer.start()
    for racer in racers:
        racer.join()
    assert sorted(results).count(201) == 1 and all(code in (201, 409) for code in results), results


def test_live_database_listing_can_be_priced_requested_and_reserved(ledger_client):
    """Regression: these routes used to look placements up only in the seed fixtures, so real vendor listings 404'd."""
    _as(ledger_client, "901", "customer", "CUSTOMER")
    estimate = ledger_client.post("/api/v1/pricing/estimate", json={"items": [{"asset_id": "VND-PUN-0001", "duration_months": 1}]})
    assert estimate.status_code == 200, estimate.text
    assert estimate.json()["estimate"]["totals"]["subtotal_display"] == 140000.0  # database rate, not a fixture rate
    order = _quoted_order_with_hold(ledger_client, "ledger-live-only-001", assets=("VND-PUN-0001",))
    assert order["items"][0]["is_demo_data"] is False
    start = (datetime.date.today() + datetime.timedelta(days=90)).isoformat()
    end = (datetime.date.today() + datetime.timedelta(days=120)).isoformat()
    held = ledger_client.post("/api/v1/bookings/holds", json={"asset_id": "VND-PUN-0001", "start_date": start, "end_date": end})
    assert held.status_code == 201, held.text
    clash = ledger_client.post("/api/v1/bookings/holds", json={"asset_id": "VND-PUN-0001", "start_date": start, "end_date": end})
    assert clash.status_code == 409
    demo_only = ledger_client.post("/api/v1/bookings/holds", json={"asset_id": "DA-PUN-010", "start_date": start, "end_date": end})
    assert demo_only.status_code == 409 and "sample inventory" in demo_only.json()["detail"]
    shared_code = ledger_client.post("/api/v1/bookings/holds", json={"asset_id": "DA-PUN-002", "start_date": start, "end_date": end})
    assert shared_code.status_code == 201, shared_code.text  # a live listing wins over a fixture with the same code
    assert ledger_client.post("/api/v1/bookings/holds", json={"asset_id": "NOPE-1", "start_date": start, "end_date": end}).status_code == 404


def test_local_demo_listings_are_reservable_idempotent_and_development_only(monkeypatch, capsys):
    """./run-local.sh publishes a few sample placements as live listings so a local checkout works end to end."""
    from app import cli
    from app.services.live_inventory import live_listing_records

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    monkeypatch.setattr(cli, "SessionLocal", sessions)
    monkeypatch.setattr(cli, "engine", engine)
    monkeypatch.setattr(settings, "APP_ENV", "development")

    with pytest.raises(SystemExit, match="bootstrap-local-demo-accounts"):
        cli.bootstrap_local_demo_listings()  # needs the local demo vendor first
    cli.bootstrap_local_demo_accounts()
    cli.bootstrap_local_demo_listings()
    with sessions() as session:
        assets = session.scalars(select(MediaAsset)).all()
        assert len(assets) == cli.LOCAL_DEMO_LISTING_COUNT
        assert {a.verification_status for a in assets} == {"Approved"} and not any(a.is_demo_data for a in assets)
        assert set(live_listing_records(session, ["DA-PUN-001", "DA-PUN-002"])) == {"DA-PUN-001", "DA-PUN-002"}
    cli.bootstrap_local_demo_listings()  # second run changes nothing
    assert "already present" in capsys.readouterr().out
    with sessions() as session:
        assert len(session.scalars(select(MediaAsset)).all()) == cli.LOCAL_DEMO_LISTING_COUNT

    monkeypatch.setattr(settings, "APP_ENV", "production")
    with pytest.raises(SystemExit, match="APP_ENV=development"):
        cli.bootstrap_local_demo_listings()
    with pytest.raises(SystemExit, match="development"):
        worker.run_local_loop()  # the Redis-free worker loop refuses production
    engine.dispose()
