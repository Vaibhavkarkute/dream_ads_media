"""Database-backed, conservative dashboard summaries.

Dashboard totals are derived from persisted records only. Marketplace fixtures,
unpaid requests, and cancelled bookings are never counted as realized sales.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.entities import (
    Area,
    Booking,
    CampaignExecution,
    CampaignOrderRequest,
    Invoice,
    MediaAsset,
    MediaAvailability,
    Payment,
    ProofOfDisplay,
    Quotation,
    Refund,
    Role,
    User,
    UserRole,
    VendorProfile,
)

ZERO = Decimal("0.00")
REALIZED_BOOKING_STATUSES = {"Confirmed", "In Execution", "Completed"}
SUCCESSFUL_REFUND_STATUSES = {"Processed", "Completed", "Refunded", "Succeeded"}
STAFF_ROLE_NAMES = {
    "sales_manager", "sales_executive", "finance_manager",
    "accounts_executive", "inventory_manager", "led_operations_manager",
    "vendor_manager", "campaign_manager", "installation_staff", "customer_support",
}


def _amount(value: Any) -> Decimal:
    return Decimal(str(value or 0))


def _money(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.01")))


def realized_sales_ex_tax(collected_gross: Decimal, quote_taxable: Decimal, quote_grand_total: Decimal) -> Decimal:
    """Allocate only verified collected cash to the quote's pre-GST taxable base."""
    if collected_gross <= ZERO or quote_taxable <= ZERO or quote_grand_total <= ZERO:
        return ZERO
    return min(quote_taxable, collected_gross * quote_taxable / quote_grand_total)


def _records(session: Session, model: Any) -> list[Any]:
    return list(session.scalars(select(model).where(model.is_deleted.is_(False))).all())


def _period_start(period: str, today: dt.date) -> dt.date | None:
    if period == "all":
        return None
    if period == "week":
        return today - dt.timedelta(days=today.weekday())
    if period == "month":
        return today.replace(day=1)
    if period == "quarter":
        return today.replace(month=((today.month - 1) // 3) * 3 + 1, day=1)
    if period == "year":
        return today.replace(month=1, day=1)
    raise ValueError("period must be all, week, month, quarter, or year")


def _in_period(row: Any, period_start: dt.date | None) -> bool:
    if period_start is None:
        return True
    created = getattr(row, "created_at", None)
    if created is None:
        return False
    return (created.date() if isinstance(created, dt.datetime) else created) >= period_start


def _dict_in_period(row: dict, period_start: dt.date | None) -> bool:
    if period_start is None:
        return True
    raw = row.get("created_at")
    if not raw:
        return False
    try:
        created = dt.datetime.fromisoformat(str(raw).replace("Z", "+00:00")).date()
    except ValueError:
        return False
    return created >= period_start


def get_owner_dashboard_snapshot(session: Session, demo_inventory: list[dict] | None = None, runtime: Any = None, period: str = "month") -> dict:
    """Summarize persisted operations; missing finance configuration stays null."""
    today = dt.date.today()
    period_start = _period_start(period, today)
    inventory = _records(session, MediaAsset)
    bookings = _records(session, Booking)
    quotations = {row.id: row for row in _records(session, Quotation)}
    payments = _records(session, Payment)
    refunds = _records(session, Refund)
    invoices = _records(session, Invoice)
    availability = _records(session, MediaAvailability)

    paid_by_booking: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for payment in payments:
        if payment.status == "Verified" and _in_period(payment, period_start):
            paid_by_booking[payment.booking_id] += _amount(payment.amount_inr)
    refunded_by_booking: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for refund in refunds:
        if refund.status in SUCCESSFUL_REFUND_STATUSES:
            refunded_by_booking[refund.booking_id] += _amount(refund.amount_inr)

    realized_bookings = [b for b in bookings if b.status in REALIZED_BOOKING_STATUSES]
    retained_by_booking = {
        b.id: max(ZERO, min(paid_by_booking[b.id], _amount(b.total_payable)) - refunded_by_booking[b.id])
        for b in realized_bookings
    }
    collected_gross = sum(retained_by_booking.values(), ZERO)
    booked_taxable = ZERO
    receivables = ZERO
    for booking in realized_bookings:
        paid_net = retained_by_booking[booking.id]
        # A completed refund does not create a new customer receivable.
        receivables += max(ZERO, _amount(booking.total_payable) - min(paid_by_booking[booking.id], _amount(booking.total_payable)))
        quote = quotations.get(booking.quotation_id)
        if quote:
            # Recognized sales are limited to cash actually collected and exclude GST.
            gross_quote = _amount(quote.grand_total)
            taxable_quote = _amount(quote.taxable_amount)
            booked_taxable += realized_sales_ex_tax(paid_net, taxable_quote, gross_quote)

    gst_invoiced = sum(
        (_amount(invoice.cgst_amount) + _amount(invoice.sgst_amount) + _amount(invoice.igst_amount or 0)
         for invoice in invoices if invoice.payment_status.lower() not in {"void", "cancelled"} and _in_period(invoice, period_start)), ZERO
    )

    # Inventory status comes from persisted availability and active booking records.
    active_asset_ids = {b.asset_id for b in bookings if b.status in REALIZED_BOOKING_STATUSES and b.end_date >= today}
    expiring_asset_ids = {
        b.asset_id for b in bookings
        if b.status in REALIZED_BOOKING_STATUSES and today <= b.end_date <= today + dt.timedelta(days=7)
    }
    avail_by_asset: dict[int, str] = {}
    for row in availability:
        if row.available_from <= today and (row.available_to is None or row.available_to >= today):
            current = avail_by_asset.get(row.asset_id)
            if row.status in {"Booked", "Held", "Blocked"} or current is None:
                avail_by_asset[row.asset_id] = row.status
    db_available = sum(1 for asset in inventory if asset.verification_status == "Approved" and asset.id not in active_asset_ids and avail_by_asset.get(asset.id) == "Available")
    db_booked = sum(1 for asset in inventory if asset.id in active_asset_ids)
    db_expiring = len(expiring_asset_ids)
    demo = [row for row in (demo_inventory or []) if row.get("is_demo_data", False)]

    area_names = {row.id: row.name for row in _records(session, Area)}
    asset_map = {row.id: row for row in inventory}
    area_sales: dict[str, dict[str, Any]] = {}
    staff_sales: dict[int, dict[str, Any]] = {}
    for booking in realized_bookings:
        quote = quotations.get(booking.quotation_id)
        asset = asset_map.get(booking.asset_id)
        if quote is None or asset is None:
            continue
        paid_net = max(ZERO, paid_by_booking[booking.id] - refunded_by_booking[booking.id])
        gross_quote = _amount(quote.grand_total)
        taxable_quote = _amount(quote.taxable_amount)
        collected_ex_tax = realized_sales_ex_tax(paid_net, taxable_quote, gross_quote)
        if collected_ex_tax <= ZERO:
            continue
        area_name = area_names.get(asset.area_id, "Unassigned area")
        row = area_sales.setdefault(area_name, {"area": area_name, "realized_net_sales_inr": ZERO, "collected_gross_inr": ZERO, "bookings": 0})
        row["realized_net_sales_inr"] += collected_ex_tax
        row["collected_gross_inr"] += paid_net
        row["bookings"] += 1
        if quote.prepared_by_id:
            staff_row = staff_sales.setdefault(quote.prepared_by_id, {"collected_net_sales_inr": ZERO, "collected_gross_inr": ZERO, "bookings": 0})
            staff_row["collected_net_sales_inr"] += collected_ex_tax
            staff_row["collected_gross_inr"] += paid_net
            staff_row["bookings"] += 1

    staff_users = session.scalars(
        select(User).join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(User.is_deleted.is_(False), User.is_active.is_(True), Role.name.in_(STAFF_ROLE_NAMES), Role.is_deleted.is_(False))
        .distinct().order_by(User.full_name.asc())
    ).all()
    staff_role_rows = session.execute(
        select(UserRole.user_id, Role.name)
        .join(Role, Role.id == UserRole.role_id)
        .where(UserRole.is_deleted.is_(False), Role.is_deleted.is_(False), Role.name.in_(STAFF_ROLE_NAMES))
    ).all()
    staff_roles: dict[int, list[str]] = defaultdict(list)
    for staff_user_id, role_name in staff_role_rows:
        staff_roles[staff_user_id].append(role_name)
    staff_rows = []
    for person in staff_users:
        sales = staff_sales.get(person.id, {})
        staff_rows.append({
            "user_id": person.id,
            "name": person.full_name,
            "email": person.email,
            "roles": sorted(staff_roles.get(person.id, [])),
            "realized_net_sales_inr": _money(sales.get("collected_net_sales_inr", ZERO)),
            "collected_gross_inr": _money(sales.get("collected_gross_inr", ZERO)),
            "attributed_bookings": sales.get("bookings", 0),
            "monthly_target_inr": None,
            "commission_inr": None,
            "base_salary_inr": None,
            "finance_configuration": "Targets, payroll and commission tiers are not configured",
        })

    campaign_requests = [row for row in _records(session, CampaignOrderRequest) if _in_period(row, period_start)]
    verified_campaign_checkouts = [row for row in campaign_requests if row.payment_status == "VERIFIED"]
    vendor_count = len(_records(session, VendorProfile))
    runtime_bookings = list(getattr(getattr(runtime, "booking_engine", None), "bookings", {}).values()) if runtime else []
    runtime_realized = [row for row in runtime_bookings if row.get("status") in REALIZED_BOOKING_STATUSES]
    runtime_cash = ZERO
    runtime_receivables = ZERO
    runtime_net_sales = ZERO
    runtime_net_complete = True
    for booking in runtime_realized:
        ledger = getattr(getattr(runtime, "payment_service", None), "booking_ledgers", {}).get(booking.get("booking_id"), {})
        verified = sum((_amount(row.get("amount_inr")) for row in ledger.get("payment_records", []) if row.get("status") == "Verified" and _dict_in_period(row, period_start)), ZERO)
        total = _amount(booking.get("total_payable"))
        verified = min(verified, total)
        refunds = getattr(getattr(runtime, "payment_service", None), "refunds", {}) if runtime else {}
        payment_ids = {row.get("payment_id") for row in ledger.get("payment_records", []) if row.get("status") == "Verified"}
        refunded = sum((_amount(row.get("amount_inr")) for row in refunds.values() if row.get("payment_id") in payment_ids and row.get("status") in SUCCESSFUL_REFUND_STATUSES), ZERO)
        retained = max(ZERO, verified - refunded)
        runtime_cash += retained
        runtime_receivables += max(ZERO, total - verified)
        if booking.get("taxable_amount") is None:
            runtime_net_complete = False
        else:
            runtime_net_sales += realized_sales_ex_tax(retained, _amount(booking.get("taxable_amount")), total)

    runtime_quotations = getattr(runtime, "quotations", {}) if runtime else {}
    runtime_documents = getattr(getattr(runtime, "gst_service", None), "documents", {}) if runtime else {}
    return {
        "observed_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "period": period,
        "period_start": period_start.isoformat() if period_start else None,
        "data_scope": "persisted_database_records",
        "inventory": {
            "database_total": len(inventory),
            "database_approved": sum(1 for row in inventory if row.verification_status == "Approved"),
            "available": db_available,
            "booked": db_booked,
            "expiring_within_7_days": db_expiring,
            "demo_inventory_count": len(demo),
            "demo_inventory_notice": "Demo inventory is excluded from financial and live availability totals.",
        },
        "sales": {
            "realized_net_sales_inr": _money(booked_taxable),
            "collected_gross_inr": _money(collected_gross),
            "pending_receivables_inr": _money(receivables),
            "issued_invoice_gst_inr": _money(gst_invoiced),
            "gst_note": "Invoice tax total excludes void invoices; credit-note adjustments are not modeled yet.",
            "vendor_payouts_payable_inr": None,
            "net_profit_margin_percent": None,
        },
        "runtime_sales": {
            "realized_net_sales_inr": _money(runtime_net_sales) if runtime_net_complete else None,
            "collected_gross_inr": _money(runtime_cash),
            "pending_receivables_inr": _money(runtime_receivables),
            "confirmed_or_completed_bookings": len(runtime_realized),
            "active_quotation_records": len(runtime_quotations),
            "issued_gst_documents": sum(1 for doc in runtime_documents.values() if doc.get("document_type") == "GST Tax Invoice"),
            "scope": "process_local_runtime",
            "note": "These service records reset when the API process restarts and are not a durable ledger.",
            "net_sales_note": "Taxable quote snapshots are missing on legacy runtime bookings." if not runtime_net_complete else None,
        },
        "pipeline": {
            "requests_total": len(campaign_requests),
            "requests_open": sum(1 for row in campaign_requests if row.status in {"REQUEST_RECEIVED", "IN_REVIEW", "QUOTATION_SENT", "PAYMENT_REVIEW", "PAYMENT_VERIFIED"}),
            "indicative_request_value_inr": _money(sum((_amount(row.total_inr) for row in campaign_requests if row.status in {"REQUEST_RECEIVED", "IN_REVIEW", "QUOTATION_SENT", "PAYMENT_REVIEW"}), ZERO)),
            "verified_checkout_count": len(verified_campaign_checkouts),
            "verified_checkout_gross_inr": _money(sum((_amount(row.final_total_inr or row.total_inr) for row in verified_campaign_checkouts), ZERO)),
            "notice": "Campaign requests are indicative leads, not sales or confirmed bookings.",
        },
        "staff": staff_rows,
        "area_sales": [
            {**row, "realized_net_sales_inr": _money(row["realized_net_sales_inr"]), "collected_gross_inr": _money(row["collected_gross_inr"])}
            for row in sorted(area_sales.values(), key=lambda item: item["realized_net_sales_inr"], reverse=True)
        ],
        "vendors": {"registered_profiles": vendor_count, "payout_ledger_configured": False},
        "configuration_gaps": ["Vendor payout ledger", "Staff targets and commission tiers", "Payroll and expense reimbursements", "Credit-note GST adjustments", "Business costs for net margin"],
    }


def get_vendor_dashboard_snapshot(session: Session, user_id: int, demo_inventory: list[dict] | None = None) -> dict:
    sample_assets = [row for row in (demo_inventory or []) if row.get("is_demo_data", False)]
    sample_vendor_names = sorted({str(row.get("vendor_name")) for row in sample_assets if row.get("vendor_name")})
    public_demo_vendor = {
        "name": sample_vendor_names[0] if len(sample_vendor_names) == 1 else "Legacy marketplace examples",
        "public_demo_listings": len(sample_assets),
        "is_demo_data": True,
        "notice": "Public sample listings are not assigned to a vendor account and do not imply a payout or verified relationship.",
    } if sample_assets else None
    profile = session.scalar(select(VendorProfile).where(VendorProfile.user_id == user_id, VendorProfile.is_deleted.is_(False)))
    if profile is None:
        return {"profile": None, "public_demo_vendor": public_demo_vendor, "inventory": {"total": 0, "approved": 0, "pending_review": 0, "occupied": 0, "expiring_within_7_days": 0}, "finance": {"collected_gross_inr": 0, "pending_payout_inr": None, "completed_payout_inr": None}, "bookings": [], "payout_ledger_configured": False}

    assets = session.scalars(select(MediaAsset).where(MediaAsset.vendor_id == profile.id, MediaAsset.is_deleted.is_(False))).all()
    asset_ids = [asset.id for asset in assets]
    bookings = session.scalars(select(Booking).where(Booking.asset_id.in_(asset_ids), Booking.is_deleted.is_(False))).all() if asset_ids else []
    today = dt.date.today()
    now = dt.datetime.utcnow()
    active = [row for row in bookings if row.status in REALIZED_BOOKING_STATUSES and row.end_date >= today]
    currently_sold = {row.asset_id for row in active if row.start_date <= today <= row.end_date}
    live_holds = [row for row in bookings if row.status in {"Awaiting Approval", "Payment Pending"}
                  and row.hold_expires_at is not None and row.hold_expires_at > now
                  and row.start_date <= today <= row.end_date]
    held_now = {row.asset_id for row in live_holds}
    upcoming_bookings = [row for row in active if row.start_date > today]
    expiring = {row.asset_id for row in active if row.end_date <= today + dt.timedelta(days=7)}
    expired_permits = sum(1 for row in assets if any(date_value is not None and date_value < today for date_value in (row.municipal_permit_expires_at, row.structural_certificate_expires_at)))
    availability_windows = session.scalars(select(MediaAvailability).where(MediaAvailability.asset_id.in_(asset_ids), MediaAvailability.is_deleted.is_(False), MediaAvailability.status == "Available", MediaAvailability.available_from <= today)).all() if asset_ids else []
    available_with_calendar = {row.asset_id for row in availability_windows if row.available_to is None or row.available_to >= today}
    available_now = sum(1 for row in assets if row.verification_status == "Approved" and not row.is_demo_data
                        and row.id not in currently_sold and row.id not in held_now and row.id in available_with_calendar)
    paid_total = ZERO
    if asset_ids:
        payments = session.scalars(
            select(Payment).join(Booking, Booking.id == Payment.booking_id)
            .where(Booking.asset_id.in_(asset_ids), Payment.status == "Verified", Payment.is_deleted.is_(False), Booking.is_deleted.is_(False))
        ).all()
        paid_total = sum((_amount(row.amount_inr) for row in payments), ZERO)
    returned_bookings = []
    for row in bookings:
        execution = session.scalar(select(CampaignExecution).where(
            CampaignExecution.booking_id == row.id, CampaignExecution.is_deleted.is_(False)
        ))
        proof_count = session.scalar(select(func.count(ProofOfDisplay.id)).where(
            ProofOfDisplay.execution_id == execution.id, ProofOfDisplay.is_deleted.is_(False)
        )) if execution else 0
        returned_bookings.append({
            "booking_code": row.booking_code, "asset_id": row.asset_id,
            "asset_code": next((asset.asset_code for asset in assets if asset.id == row.asset_id), None),
            "asset_title": next((asset.title for asset in assets if asset.id == row.asset_id), "Media placement"),
            "start_date": row.start_date.isoformat(), "end_date": row.end_date.isoformat(),
            "status": row.status, "total_payable_inr": _money(_amount(row.total_payable)),
            "hold_expires_at": row.hold_expires_at.isoformat() if row.hold_expires_at else None,
            "customer_name": (session.get(User, row.customer_id).full_name if session.get(User, row.customer_id) else "Customer record unavailable"),
            "customer_email": (session.get(User, row.customer_id).email if session.get(User, row.customer_id) else None),
            "execution_status": execution.execution_status if execution else "Not Started",
            "proof_count": proof_count or 0,
        })
    return {
        "profile": {
            "business_name": profile.business_name,
            "verification_status": profile.verification_status,
            "headquarters_city": profile.headquarters_city,
            "gstin_on_file": bool(profile.gst_number),
            "pan_on_file": bool(profile.pan_number),
            "license_on_file": bool(profile.pmc_license_no),
        },
        "public_demo_vendor": public_demo_vendor,
        "inventory": {
            "total": len(assets),
            "approved": sum(1 for row in assets if row.verification_status == "Approved"),
            "pending_review": sum(1 for row in assets if row.verification_status in {"Pending Verification", "Under Review"}),
            "occupied": len({row.asset_id for row in active}),
            "expiring_within_7_days": len(expiring),
            "available_now": available_now,
            "sold_out_now": len(currently_sold),
            "on_hold_now": len(held_now),
            "demo_assets": sum(1 for row in assets if row.is_demo_data),
            "live_assets": sum(1 for row in assets if not row.is_demo_data),
            "upcoming_bookings": len(upcoming_bookings),
            "expired_permits": expired_permits,
        },
        "finance": {"collected_gross_inr": _money(paid_total), "pending_payout_inr": None, "completed_payout_inr": None},
        "bookings": returned_bookings,
        "payout_ledger_configured": False,
        "finance_notice": "Verified customer receipts are shown. Vendor payout values require a payout ledger and are intentionally not estimated.",
    }
