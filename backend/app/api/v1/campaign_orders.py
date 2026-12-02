"""Authenticated, durable campaign order requests from public inventory."""
import datetime
import math
import secrets
import uuid
from decimal import Decimal
from typing import Literal, Optional
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, condecimal
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.runtime import kernel
from app.core.config import settings
from app.core.dependencies import require_permission, require_portal_scope
from app.db import get_db
from app.models.entities import (
    Booking, CampaignOrderRequest, MediaAsset, MediaAvailability, MediaPricing,
    Quotation, QuotationItem, User,
)
from app.services import ledger_service as ledger
from app.services.live_inventory import led_max_slots, resolve_placements
from app.services.pricing_engine import calculate_quotation_pricing
from app.services.notifications import notify_roles, notify_user

router = APIRouter(prefix="/campaign-orders", tags=["campaign orders"])

CAMPAIGN_OPERATIONS_ROLES = {
    "owner", "sales_manager", "sales_executive", "campaign_manager",
    "customer_support", "vendor_manager", "inventory_manager",
}
PAYMENT_OPERATIONS_ROLES = {
    "owner", "finance_manager", "accounts_executive", "sales_manager",
}


class CampaignOrderItem(BaseModel):
    asset_id: str = Field(min_length=1, max_length=64)
    slots_requested: int = Field(default=1, ge=1, le=120)


class CampaignOrderRequestBody(BaseModel):
    items: List[CampaignOrderItem] = Field(min_length=1, max_length=50)
    start_date: datetime.date
    end_date: datetime.date
    idempotency_key: str = Field(min_length=16, max_length=64, pattern=r"^[A-Za-z0-9._:-]+$")


def build_order_response(order: CampaignOrderRequest) -> dict:
    return {
        "order_id": order.order_id,
        "status": order.status,
        "message": "Request received — availability is not yet confirmed.",
        "start_date": order.start_date.isoformat(),
        "end_date": order.end_date.isoformat(),
        "items": order.items_snapshot,
        "pricing": order.pricing_snapshot,
        "total_inr": float(order.total_inr),
        "final_total_inr": float(order.final_total_inr) if order.final_total_inr is not None else None,
        "payment_method": order.payment_method,
        "payment_status": order.payment_status,
        "payment_reference": order.payment_reference,
        "payment_review_note": order.payment_review_note,
        "payment_submitted_at": order.payment_submitted_at.isoformat() if order.payment_submitted_at else None,
        "payment_verified_at": order.payment_verified_at.isoformat() if order.payment_verified_at else None,
        "place_of_supply_state_code": order.place_of_supply_state_code,
        "supply_type": ledger.supply_type(order.place_of_supply_state_code),
        "created_at": order.created_at.isoformat() if order.created_at else None,
    }


def hold_details(session: Session, order: CampaignOrderRequest) -> dict:
    quote = session.scalar(select(Quotation).where(
        Quotation.quotation_number == f"COR-HOLD-{order.order_id}", Quotation.is_deleted.is_(False)
    ))
    if quote is None:
        return {"hold_status": "NOT_RESERVED", "hold_expires_at": None, "booking_codes": []}
    rows = session.scalars(select(Booking).where(
        Booking.quotation_id == quote.id, Booking.is_deleted.is_(False)
    ).order_by(Booking.id.asc())).all()
    now = datetime.datetime.utcnow()
    active = [row for row in rows if row.status in {"Awaiting Approval", "Payment Pending"}
              and row.hold_expires_at is not None and row.hold_expires_at > now]
    confirmed = [row for row in rows if row.status in {"Confirmed", "In Execution", "Completed"}]
    state = "CONFIRMED" if confirmed else "ACTIVE" if active else "EXPIRED" if rows else "NOT_RESERVED"
    expires = min((row.hold_expires_at for row in active), default=None)
    return {"hold_status": state, "hold_expires_at": expires.isoformat() if expires else None,
            "booking_codes": [row.booking_code for row in rows]}


def _get_existing_order(session: Session, customer_subject: str, idempotency_key: str):
    return session.scalar(
        select(CampaignOrderRequest).where(
            CampaignOrderRequest.customer_subject == customer_subject,
            CampaignOrderRequest.idempotency_key == idempotency_key,
            CampaignOrderRequest.is_deleted.is_(False),
        )
    )


def _same_request(order: CampaignOrderRequest, start_date: datetime.date, end_date: datetime.date, items: list) -> bool:
    return (
        order.start_date == start_date
        and order.end_date == end_date
        and [(item["asset_id"], item["slots_requested"]) for item in order.items_snapshot]
        == [(item["asset_id"], item["slots_requested"]) for item in items]
    )


@router.post("", status_code=status.HTTP_201_CREATED)
def create_campaign_order(
    payload: CampaignOrderRequestBody,
    user=Depends(require_portal_scope("CUSTOMER")),
    session: Session = Depends(get_db),
):
    if payload.start_date < datetime.date.today():
        raise HTTPException(status_code=422, detail="Campaigns must start today or later.")
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=422, detail="end_date must be on or after start_date.")
    if (payload.end_date - payload.start_date).days > 36 * 30:
        raise HTTPException(status_code=422, detail="Campaign duration cannot exceed 36 billable months of 30 days each.")

    requested = sorted(payload.items, key=lambda item: item.asset_id)
    if len({item.asset_id for item in requested}) != len(requested):
        raise HTTPException(status_code=422, detail="Select each placement once and adjust its LED slot count.")

    inventory = resolve_placements(session, [item.asset_id for item in requested], kernel.filter_inventory())
    price_items = []
    item_snapshots = []
    duration_months = max(1, math.ceil((payload.end_date - payload.start_date).days / 30))
    for requested_item in requested:
        asset = inventory.get(requested_item.asset_id)
        if asset is None:
            raise HTTPException(status_code=404, detail=f"Approved placement {requested_item.asset_id} was not found.")
        is_led = bool(asset.get("is_digital")) or asset.get("format_code") == "LED"
        if requested_item.slots_requested > 1 and not is_led:
            raise HTTPException(status_code=422, detail="Multiple slots can only be requested for LED placements.")
        if is_led:
            max_slots = led_max_slots(asset, kernel.booking_engine.led_engine.screen_configs)
            if requested_item.slots_requested > max_slots:
                raise HTTPException(status_code=422, detail=f"This LED placement supports at most {max_slots} slots per request.")
        price_items.append({
            **asset,
            "display_cost_pm": asset["display_cost_pm"] * requested_item.slots_requested,
            "duration_months": duration_months,
        })
        item_snapshots.append({
            "asset_id": asset["id"],
            "title": asset["title"],
            "area": asset["area"],
            "city": asset["city"],
            "format_code": asset["format_code"],
            "slots_requested": requested_item.slots_requested,
            "indicative_monthly_rate_inr": asset["display_cost_pm"] * requested_item.slots_requested,
            "is_demo_data": bool(asset.get("is_demo_data", False)),
        })

    customer_subject = str(user["sub"])
    # Registered customers are taxed by the state in their GSTIN (IGST outside Maharashtra); others by the supplier state.
    place_of_supply, _gstin = ledger.customer_tax_identity(session, int(customer_subject))
    try:
        quote = calculate_quotation_pricing(price_items, place_of_supply_state_code=place_of_supply,
                                            company_state_code=settings.COMPANY_STATE_CODE)
    except (KeyError, TypeError, ValueError):
        raise HTTPException(status_code=422, detail="The campaign estimate could not be calculated for these placements.")
    existing = _get_existing_order(session, customer_subject, payload.idempotency_key)
    if existing:
        if not _same_request(existing, payload.start_date, payload.end_date, item_snapshots):
            raise HTTPException(status_code=409, detail="This idempotency key was already used for a different request.")
        return {"order": build_order_response(existing), "pricing": existing.pricing_snapshot, "replayed": True}

    order = CampaignOrderRequest(
        order_id=f"COR-{uuid.uuid4().hex[:20].upper()}",
        customer_subject=customer_subject,
        idempotency_key=payload.idempotency_key,
        start_date=payload.start_date,
        end_date=payload.end_date,
        status="REQUEST_RECEIVED",
        items_snapshot=item_snapshots,
        pricing_snapshot=quote,
        total_inr=Decimal(str(quote["grand_total"])),
        place_of_supply_state_code=place_of_supply,
    )
    session.add(order)
    notify_roles(session, CAMPAIGN_OPERATIONS_ROLES,
                 event_type="campaign_request", title="New campaign request",
                 body=f"{order.order_id}: a customer requested {len(item_snapshots)} placement(s) for {payload.start_date} to {payload.end_date}. Confirm availability and prepare a final quote.")
    try:
        session.commit()
        session.refresh(order)
    except IntegrityError:
        session.rollback()
        existing = _get_existing_order(session, customer_subject, payload.idempotency_key)
        if existing and _same_request(existing, payload.start_date, payload.end_date, item_snapshots):
            return {"order": build_order_response(existing), "pricing": existing.pricing_snapshot, "replayed": True}
        if existing:
            raise HTTPException(status_code=409, detail="This idempotency key was already used for a different request.")
        raise HTTPException(status_code=503, detail="The campaign request could not be saved. Please retry.")

    return {"order": build_order_response(order), "pricing": quote, "replayed": False}


@router.get("/mine")
def list_my_campaign_orders(
    user=Depends(require_portal_scope("CUSTOMER")),
    session: Session = Depends(get_db),
):
    orders = session.scalars(
        select(CampaignOrderRequest)
        .where(
            CampaignOrderRequest.customer_subject == str(user["sub"]),
            CampaignOrderRequest.is_deleted.is_(False),
        )
        .order_by(CampaignOrderRequest.created_at.desc())
        .limit(100)
    ).all()
    return [{**build_order_response(order), **hold_details(session, order),
             "invoices": ledger.order_invoices(session, order), "refunds": ledger.order_refunds(session, order)}
            for order in orders]


@router.post("/{order_id}/hold")
def reserve_campaign_hold(
    order_id: str,
    user=Depends(require_portal_scope("CUSTOMER")),
    session: Session = Depends(get_db),
):
    """Create a durable 15-minute hold for every live placement in a final quote."""
    order = session.scalar(select(CampaignOrderRequest).where(
        CampaignOrderRequest.order_id == order_id,
        CampaignOrderRequest.customer_subject == str(user["sub"]),
        CampaignOrderRequest.is_deleted.is_(False),
    ).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="Campaign request was not found.")
    if order.status != "QUOTATION_SENT" or order.final_total_inr is None:
        raise HTTPException(status_code=409, detail="A hold is available after the team confirms dates and sends a final quote.")
    if order.payment_status == "VERIFIED":
        return {**build_order_response(order), **hold_details(session, order)}

    quote_number = f"COR-HOLD-{order.order_id}"
    quote = session.scalar(select(Quotation).where(
        Quotation.quotation_number == quote_number, Quotation.is_deleted.is_(False)
    ).with_for_update())
    now = datetime.datetime.utcnow()
    if quote:
        old_rows = session.scalars(select(Booking).where(
            Booking.quotation_id == quote.id, Booking.is_deleted.is_(False)
        ).with_for_update()).all()
        active = [row for row in old_rows if row.status in {"Awaiting Approval", "Payment Pending"}
                  and row.hold_expires_at is not None and row.hold_expires_at > now]
        if old_rows and (len(active) == len(old_rows) or any(row.status in {"Confirmed", "In Execution", "Completed"} for row in old_rows)):
            return {**build_order_response(order), **hold_details(session, order)}
        for row in old_rows:
            if row.status in {"Awaiting Approval", "Payment Pending"}:
                row.status = "Cancelled"
                row.hold_expires_at = None

    items = {str(item.get("asset_id")): item for item in order.items_snapshot}
    assets = session.scalars(select(MediaAsset).where(
        MediaAsset.asset_code.in_(list(items)), MediaAsset.is_deleted.is_(False)
    ).with_for_update()).all() if items else []
    if len(assets) != len(items):
        session.rollback()
        raise HTTPException(status_code=409, detail="A placement is no longer in the live inventory. Ask staff to revise the quote.")
    if any(asset.is_demo_data or asset.verification_status != "Approved" for asset in assets):
        session.rollback()
        raise HTTPException(status_code=409, detail="Sample or unapproved placements cannot be reserved. Choose a verified live listing.")
    asset_ids = [asset.id for asset in assets]
    prices = {row.asset_id: row for row in session.scalars(select(MediaPricing).where(
        MediaPricing.asset_id.in_(asset_ids), MediaPricing.is_deleted.is_(False)
    )).all()}
    if len(prices) != len(assets):
        session.rollback()
        raise HTTPException(status_code=409, detail="Live pricing is incomplete. Ask staff for a revised quote.")
    now = datetime.datetime.utcnow()
    for asset in assets:
        window = session.scalar(select(MediaAvailability.id).where(
            MediaAvailability.asset_id == asset.id, MediaAvailability.status == "Available",
            MediaAvailability.is_deleted.is_(False), MediaAvailability.available_from <= order.start_date,
            (MediaAvailability.available_to.is_(None) | (MediaAvailability.available_to >= order.end_date)),
        ).limit(1))
        if window is None:
            session.rollback()
            raise HTTPException(status_code=409, detail=f"Availability for {asset.asset_code} changed. Refresh the quote.")
        conflict = session.scalar(select(Booking.id).where(
            Booking.asset_id == asset.id, Booking.is_deleted.is_(False),
            Booking.start_date <= order.end_date, Booking.end_date >= order.start_date,
            Booking.status.in_(["Confirmed", "In Execution", "Awaiting Approval", "Payment Pending"]),
            (Booking.hold_expires_at.is_(None) | (Booking.hold_expires_at > now)),
        ).limit(1))
        if conflict:
            session.rollback()
            raise HTTPException(status_code=409, detail=f"{asset.asset_code} was reserved for overlapping dates. Refresh availability.")

    snapshot = order.pricing_snapshot or {}
    if quote is None:
        quote = Quotation(
            quotation_number=quote_number, customer_id=int(user["sub"]),
            subtotal_display=Decimal(str(snapshot.get("subtotal_display", 0))),
            installation_total=Decimal(str(snapshot.get("installation_total", 0))),
            printing_total=Decimal(str(snapshot.get("printing_total", 0))),
            additional_services_total=Decimal(str(snapshot.get("additional_services_total", 0))),
            platform_commission=Decimal(str(snapshot.get("platform_commission", 0))),
            taxable_amount=Decimal(str(snapshot.get("taxable_amount", 0))),
            gst_amount=Decimal(str(snapshot.get("gst_amount", 0))),
            grand_total=order.final_total_inr, valid_until=order.end_date, status="Quotation Sent",
        )
        session.add(quote)
        session.flush()
    else:
        quote.status = "Quotation Sent"
        quote.valid_until = order.end_date

    lines = {str(line.get("asset_id")): line for line in snapshot.get("line_items", [])}
    expires = now + datetime.timedelta(minutes=15)
    line_values = {asset.asset_code: Decimal(str(lines.get(asset.asset_code, {}).get("line_total", 0))) for asset in assets}
    line_basis = sum(line_values.values(), Decimal("0.00"))
    remaining_total = Decimal(str(order.final_total_inr))
    for index, asset in enumerate(assets):
        line = lines.get(asset.asset_code, {})
        price = prices[asset.id]
        monthly = Decimal(str(line.get("monthly_rate", price.display_cost_monthly)))
        installation = Decimal(str(line.get("installation_charge", price.installation_charge)))
        printing = Decimal(str(line.get("printing_charge", price.printing_charge)))
        months = int(line.get("duration_months", 1))
        session.add(QuotationItem(
            quotation_id=quote.id, asset_id=asset.id, duration_months=months,
            monthly_rate=monthly, installation_charge=installation, printing_charge=printing,
            line_total=Decimal(str(line.get("line_total", monthly * months + installation + printing))),
        ))
        session.add(Booking(
            booking_code=f"BKG-{secrets.token_hex(8).upper()}", quotation_id=quote.id,
            customer_id=int(user["sub"]), asset_id=asset.id, start_date=order.start_date,
            end_date=order.end_date, status="Awaiting Approval", hold_expires_at=expires,
            total_payable=(remaining_total if index == len(assets) - 1 else
                           (Decimal(str(order.final_total_inr)) * line_values[asset.asset_code] / line_basis).quantize(Decimal("0.01")) if line_basis else
                           (Decimal(str(order.final_total_inr)) / max(1, len(assets))).quantize(Decimal("0.01"))),
        ))
        if index < len(assets) - 1:
            remaining_total -= (Decimal(str(order.final_total_inr)) * line_values[asset.asset_code] / line_basis).quantize(Decimal("0.01")) if line_basis else (Decimal(str(order.final_total_inr)) / max(1, len(assets))).quantize(Decimal("0.01"))
    notify_roles(session, CAMPAIGN_OPERATIONS_ROLES | PAYMENT_OPERATIONS_ROLES,
                 event_type="campaign_hold", title="Customer reserved campaign media",
                 body=f"{order.order_id}: customer created a 15-minute hold. Review checkout before expiry.")
    session.commit()
    return {**build_order_response(order), **hold_details(session, order)}


@router.get("")
def list_campaign_order_queue(
    user=Depends(require_permission("manage:enquiries")),
    session: Session = Depends(get_db),
):
    orders = session.scalars(
        select(CampaignOrderRequest)
        .where(CampaignOrderRequest.is_deleted.is_(False))
        .order_by(CampaignOrderRequest.created_at.desc())
        .limit(100)
    ).all()
    customer_ids = {int(order.customer_subject) for order in orders if order.customer_subject.isdigit()}
    customers = {str(account.id): account for account in session.scalars(select(User).where(User.id.in_(customer_ids))).all()} if customer_ids else {}
    return [{**build_order_response(order), "customer": {
        "name": customers[order.customer_subject].full_name,
        "email": customers[order.customer_subject].email,
    } if order.customer_subject in customers else None} for order in orders]


class CampaignOrderStatusUpdate(BaseModel):
    status: str = Field(pattern=r"^(IN_REVIEW|QUOTATION_SENT|DECLINED|CANCELLED)$")
    final_total_inr: Optional[condecimal(gt=0, max_digits=14, decimal_places=2)] = None


class CampaignCheckoutRequest(BaseModel):
    payment_method: Literal["CASH", "BANK_TRANSFER"]
    payment_reference: Optional[str] = Field(default=None, max_length=128, pattern=r"^[A-Za-z0-9._/-]*$")


class CampaignPaymentReview(BaseModel):
    decision: Literal["VERIFIED", "REJECTED"]
    note: Optional[str] = Field(default=None, max_length=1000)


@router.post("/{order_id}/checkout")
def submit_checkout(
    order_id: str,
    payload: CampaignCheckoutRequest,
    user=Depends(require_portal_scope("CUSTOMER")),
    session: Session = Depends(get_db),
):
    order = session.scalar(select(CampaignOrderRequest).where(
        CampaignOrderRequest.order_id == order_id,
        CampaignOrderRequest.customer_subject == str(user["sub"]),
        CampaignOrderRequest.is_deleted.is_(False),
    ).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="Campaign request was not found.")
    if order.status != "QUOTATION_SENT" or order.final_total_inr is None:
        raise HTTPException(status_code=409, detail="Checkout opens after the team confirms dates and sends your final quote.")
    if order.payment_status == "PENDING_REVIEW":
        raise HTTPException(status_code=409, detail="Your payment is already waiting for staff verification.")
    if order.payment_status == "VERIFIED":
        raise HTTPException(status_code=409, detail="This campaign payment has already been verified.")
    if payload.payment_method == "BANK_TRANSFER" and not payload.payment_reference:
        raise HTTPException(status_code=422, detail="Enter the bank transfer reference to submit for reconciliation.")
    quote = session.scalar(select(Quotation).where(
        Quotation.quotation_number == f"COR-HOLD-{order.order_id}", Quotation.is_deleted.is_(False)
    ).with_for_update())
    if quote is None:
        raise HTTPException(status_code=409, detail="Reserve the quoted media for 15 minutes before submitting checkout.")
    now = datetime.datetime.utcnow()
    holds = session.scalars(select(Booking).where(
        Booking.quotation_id == quote.id, Booking.is_deleted.is_(False),
        Booking.status == "Awaiting Approval", Booking.hold_expires_at > now,
    ).with_for_update()).all()
    if len(holds) != len(order.items_snapshot):
        raise HTTPException(status_code=409, detail="Your media hold expired. Reserve the placements again before checkout.")
    order.payment_method = payload.payment_method
    order.payment_reference = payload.payment_reference.strip() if payload.payment_reference else None
    order.payment_status = "PENDING_REVIEW"
    order.payment_submitted_at = datetime.datetime.utcnow()
    order.status = "PAYMENT_REVIEW"
    review_hold_until = now + datetime.timedelta(hours=settings.PAYMENT_REVIEW_HOLD_HOURS)
    for booking in holds:
        ledger.transition_booking(session, booking, "Payment Pending", int(user["sub"]),
                                  f"{payload.payment_method.replace('_', ' ').title()} payment submitted for {order.order_id}.")
        # Keep the dates reserved while finance reconciles the payment. Leaving the original
        # 15-minute expiry let the dates be re-sold (and the worker cancel the hold) mid-review.
        booking.hold_expires_at = review_hold_until
    notify_roles(session, PAYMENT_OPERATIONS_ROLES,
                 event_type="payment_review", title="Payment needs verification",
                 body=f"{order.order_id}: customer submitted {payload.payment_method.lower()} payment for ₹{order.final_total_inr}. Reconcile and verify in staff finance.")
    session.commit()
    session.refresh(order)
    return {**build_order_response(order), **hold_details(session, order)}


@router.get("/payment-review")
def list_payment_review_queue(
    user=Depends(require_permission("manage:payments")),
    session: Session = Depends(get_db),
):
    orders = session.scalars(select(CampaignOrderRequest).where(
        CampaignOrderRequest.payment_status == "PENDING_REVIEW",
        CampaignOrderRequest.is_deleted.is_(False),
    ).order_by(CampaignOrderRequest.payment_submitted_at.asc()).limit(200)).all()
    customer_ids = {int(order.customer_subject) for order in orders if order.customer_subject.isdigit()}
    customers = {str(account.id): account for account in session.scalars(select(User).where(User.id.in_(customer_ids))).all()} if customer_ids else {}
    return [{**build_order_response(order), "customer": {
        "name": customers[order.customer_subject].full_name,
        "email": customers[order.customer_subject].email,
    } if order.customer_subject in customers else None} for order in orders]


@router.patch("/{order_id}/payment-review")
def review_campaign_payment(
    order_id: str,
    payload: CampaignPaymentReview,
    user=Depends(require_permission("manage:payments")),
    session: Session = Depends(get_db),
):
    order = session.scalar(select(CampaignOrderRequest).where(
        CampaignOrderRequest.order_id == order_id,
        CampaignOrderRequest.is_deleted.is_(False),
    ).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="Campaign request was not found.")
    if order.status != "PAYMENT_REVIEW" or order.payment_status != "PENDING_REVIEW":
        raise HTTPException(status_code=409, detail="This payment is not waiting for review.")
    quote = session.scalar(select(Quotation).where(
        Quotation.quotation_number == f"COR-HOLD-{order.order_id}", Quotation.is_deleted.is_(False)
    ).with_for_update())
    bookings = session.scalars(select(Booking).where(
        Booking.quotation_id == quote.id, Booking.is_deleted.is_(False)
    ).with_for_update()).all() if quote else []
    invoices = []
    if payload.decision == "VERIFIED":
        review_now = datetime.datetime.utcnow()
        lapsed = [row.booking_code for row in bookings if row.status != "Payment Pending"
                  or (row.hold_expires_at is not None and row.hold_expires_at <= review_now)]
        if not bookings or lapsed:
            # Never confirm a hold that lapsed or was cancelled: its dates may already be sold.
            raise HTTPException(status_code=409, detail=(
                "The media hold for this payment is no longer active"
                + (f" ({', '.join(lapsed)})" if lapsed else "")
                + (". Refund the captured online payment from the refunds queue." if order.payment_method == "RAZORPAY"
                   else ". Reject the payment so the customer can reserve the placements again, then verify.")))
        # Durable ledger: one verified payment and one GST tax invoice per booking, bookings confirmed with history.
        invoices = ledger.confirm_paid_order(
            session, order, bookings, method=order.payment_method or "BANK_TRANSFER",
            reference=order.payment_reference, actor_user_id=int(user["sub"]),
            note=payload.note.strip() if payload.note else None)
    else:
        if order.payment_method == "RAZORPAY":
            raise HTTPException(status_code=409, detail="This online payment was captured by Razorpay. Issue a refund instead of rejecting it.")
        order.payment_status = "REJECTED"
        order.status = "QUOTATION_SENT"
        order.payment_reference = None
        order.payment_submitted_at = None
        order.payment_review_note = payload.note.strip() if payload.note else "Payment was not verified. Please contact the team."
        for booking in bookings:
            if booking.status in {"Awaiting Approval", "Payment Pending"}:
                ledger.transition_booking(session, booking, "Cancelled", int(user["sub"]),
                                          f"Payment rejected for {order.order_id}.")
    numbers = ", ".join(invoice.invoice_number for invoice in invoices)
    notify_user(session, int(order.customer_subject), event_type="payment_update",
                title="Campaign payment reviewed",
                body=(f"{order.order_id}: payment was verified and the booking is confirmed. Tax invoice(s): {numbers}." if payload.decision == "VERIFIED"
                      else f"{order.order_id}: payment needs correction. {order.payment_review_note or ''}"))
    session.commit()
    session.refresh(order)
    return {**build_order_response(order), **hold_details(session, order), "invoices": ledger.order_invoices(session, order)}


@router.patch("/{order_id}/status")
def update_campaign_order_status(
    order_id: str,
    payload: CampaignOrderStatusUpdate,
    user=Depends(require_permission("manage:enquiries")),
    session: Session = Depends(get_db),
):
    order = session.scalar(
        select(CampaignOrderRequest).where(
            CampaignOrderRequest.order_id == order_id,
            CampaignOrderRequest.is_deleted.is_(False),
        ).with_for_update()
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Campaign request not found.")
    allowed_transitions = {
        "REQUEST_RECEIVED": {"IN_REVIEW", "DECLINED"},
        "IN_REVIEW": {"QUOTATION_SENT", "DECLINED", "CANCELLED"},
        "QUOTATION_SENT": {"CANCELLED"},
    }
    if payload.status == "QUOTATION_SENT" and payload.final_total_inr is None:
        raise HTTPException(status_code=422, detail="Set the confirmed final bill amount when sending a quote.")
    if payload.status not in allowed_transitions.get(order.status, set()):
        raise HTTPException(status_code=409, detail=f"Cannot move request from {order.status} to {payload.status}.")
    order.status = payload.status
    if payload.status == "QUOTATION_SENT":
        order.final_total_inr = Decimal(str(payload.final_total_inr))
        try:
            notify_user(session, int(order.customer_subject), event_type="quote_ready",
                        title="Your campaign quote is ready",
                        body=f"{order.order_id}: staff confirmed dates and sent a final total of ₹{order.final_total_inr}. Review it in your customer portal.")
        except (TypeError, ValueError):
            pass
    session.commit()
    session.refresh(order)
    return build_order_response(order)
