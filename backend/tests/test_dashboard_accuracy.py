import datetime as dt
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models.entities import Base
from app.services.analytics_and_expiry_service import ProductionAnalyticsAndExpiryService
from app.services.dashboard_service import get_owner_dashboard_snapshot, realized_sales_ex_tax


def test_realized_sales_excludes_gst_proportionally_and_caps_at_quote_taxable():
    assert realized_sales_ex_tax(Decimal("59000"), Decimal("100000"), Decimal("118000")) == Decimal("50000")
    assert realized_sales_ex_tax(Decimal("200000"), Decimal("100000"), Decimal("118000")) == Decimal("100000")
    assert realized_sales_ex_tax(Decimal("0"), Decimal("100000"), Decimal("118000")) == Decimal("0")


def test_sales_period_uses_verified_payments_not_inventory_rates():
    today = dt.date.today()
    asset = {"id": "ASSET-1", "area": "FC Road", "title": "Test board", "status": "Approved", "is_immediate": True, "availability": "Immediate", "display_cost_pm": 140000, "format_code": "FL", "lat": 18.5, "lng": 73.8}
    bookings = {
        "paid": {"booking_id": "paid", "asset_id": "ASSET-1", "status": "Confirmed", "start_date": today, "end_date": today + dt.timedelta(days=20), "total_payable": 118000, "taxable_amount": 100000, "grand_total": 118000},
        "cancelled": {"booking_id": "cancelled", "asset_id": "ASSET-1", "status": "Cancelled", "start_date": today, "end_date": today + dt.timedelta(days=20), "total_payable": 118000, "taxable_amount": 100000, "grand_total": 118000},
        "unpaid": {"booking_id": "unpaid", "asset_id": "ASSET-1", "status": "Confirmed", "start_date": today, "end_date": today + dt.timedelta(days=20), "total_payable": 118000, "taxable_amount": 100000, "grand_total": 118000},
    }
    ledgers = {
        "paid": {"payment_records": [{"status": "Verified", "amount_inr": 59000, "created_at": dt.datetime.now(dt.timezone.utc).isoformat()}]},
        "cancelled": {"payment_records": [{"status": "Verified", "amount_inr": 59000, "created_at": dt.datetime.now(dt.timezone.utc).isoformat()}]},
        "unpaid": {"payment_records": [{"status": "Failed", "amount_inr": 118000}]},
    }
    analytics = ProductionAnalyticsAndExpiryService([asset], bookings, ledgers)
    summary = analytics.get_period_sales_metrics("month")
    assert summary["gross_revenue_inr"] == 59000
    assert summary["taxable_revenue_inr"] == 50000
    assert summary["banners_sold_count"] == 1


def test_owner_snapshot_keeps_demo_inventory_out_of_real_sales():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    demo_inventory = [{"id": "DA-PUN-001", "is_demo_data": True, "display_cost_pm": 140000}]
    with Session(engine) as session:
        snapshot = get_owner_dashboard_snapshot(session, demo_inventory, period="all")
    assert snapshot["inventory"]["demo_inventory_count"] == 1
    assert snapshot["inventory"]["database_total"] == 0
    assert snapshot["sales"]["realized_net_sales_inr"] == 0
    assert snapshot["sales"]["vendor_payouts_payable_inr"] is None
