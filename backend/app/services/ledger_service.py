"""Durable payment ledger: verified payments, GST tax invoices, credit notes and refunds in the database.

Everything here runs inside the caller's transaction and never commits, so a payment, its invoices and the
booking confirmations either all persist or none do. Document numbers come from ``document_sequences`` under a
row lock, which keeps them unique and gap-free across API replicas.
"""
from __future__ import annotations

import datetime as dt
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import (
    Booking,
    BookingStatusHistory,
    CampaignOrderRequest,
    CustomerProfile,
    DocumentSequence,
    Invoice,
    MediaAsset,
    Payment,
    Quotation,
    Refund,
)
from app.services.booking_engine import ALLOWED_TRANSITIONS
from app.services.gst_billing_service import normalize_gstin

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
IST = ZoneInfo("Asia/Kolkata")
DOCUMENT_CODES = {"INV": "GST Tax Invoice", "CRN": "Credit Note"}
MAX_SEQUENCE = 99999  # five digits keeps "<prefix>/<2627>/INV00001" within GST Rule 46's 16 characters
ACTIVE_HOLD_STATUSES = {"Awaiting Approval", "Payment Pending"}
REFUNDABLE_PAYMENT_STATUSES = {"Verified"}
OPEN_REFUND_STATUSES = {"Refund Pending", "Processed"}


class LedgerError(ValueError):
    """A ledger rule was violated; the API maps it to 409/422."""


def money(value) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def utcnow() -> dt.datetime:
    return dt.datetime.utcnow()


def today_ist() -> dt.date:
    return dt.datetime.now(IST).date()


def financial_year(on: dt.date) -> tuple[str, str]:
    """Indian financial year (April–March) as ("2026-27", "2627")."""
    start = on.year if on.month >= 4 else on.year - 1
    return f"{start}-{(start + 1) % 100:02d}", f"{start % 100:02d}{(start + 1) % 100:02d}"


def _ensure_sequence_row(session: Session, fy_label: str, code: str) -> None:
    values = {"financial_year": fy_label, "document_code": code, "last_value": 0, "updated_at": utcnow()}
    dialect = session.get_bind().dialect.name
    if dialect in {"postgresql", "sqlite"}:
        if dialect == "postgresql":
            from sqlalchemy.dialects.postgresql import insert
        else:
            from sqlalchemy.dialects.sqlite import insert
        session.execute(insert(DocumentSequence).values(**values)
                        .on_conflict_do_nothing(index_elements=["financial_year", "document_code"]))
    elif session.scalar(select(DocumentSequence.id).where(DocumentSequence.financial_year == fy_label,
                                                          DocumentSequence.document_code == code)) is None:
        session.add(DocumentSequence(**values))
        session.flush()


def allocate_document_number(session: Session, code: str, issued_on: Optional[dt.date] = None) -> tuple[str, str]:
    """Return (document number, financial-year label) for an INV or CRN document.

    The sequence row is locked until the caller's transaction ends, so concurrent issuers queue instead of
    reusing a number, and a rolled-back transaction gives its number back.
    """
    if code not in DOCUMENT_CODES:
        raise LedgerError(f"Unsupported GST document code: {code}")
    fy_label, fy_short = financial_year(issued_on or today_ist())
    _ensure_sequence_row(session, fy_label, code)
    sequence = session.scalar(
        select(DocumentSequence)
        .where(DocumentSequence.financial_year == fy_label, DocumentSequence.document_code == code)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if sequence.last_value >= MAX_SEQUENCE:
        raise LedgerError(f"{DOCUMENT_CODES[code]} numbering for {fy_label} is exhausted.")
    sequence.last_value += 1
    sequence.updated_at = utcnow()
    session.flush()
    return f"{settings.GST_DOCUMENT_PREFIX}/{fy_short}/{code}{sequence.last_value:05d}", fy_label


def supplier_gstin() -> Optional[str]:
    try:
        return normalize_gstin(settings.COMPANY_GSTIN) or None
    except ValueError:
        return None


def customer_tax_identity(session: Session, customer_id: int) -> tuple[str, Optional[str]]:
    """Place-of-supply state code and GSTIN for a customer.

    A registered customer is taxed by the state code in its GSTIN; an unregistered customer by the supplier's
    state, which is where an unregistered recipient's supply of advertising services is located by default.
    """
    profile = session.scalar(select(CustomerProfile).where(CustomerProfile.user_id == customer_id,
                                                           CustomerProfile.is_deleted.is_(False)))
    gstin = None
    if profile and profile.gst_number:
        try:
            gstin = normalize_gstin(profile.gst_number) or None
        except ValueError:
            gstin = None
    return (gstin[:2] if gstin else settings.COMPANY_STATE_CODE), gstin


def split_inclusive_amount(gross, gst_rate, place_of_supply_state_code: str) -> dict:
    """Back-calculate taxable value and CGST/SGST or IGST from a tax-inclusive amount, paise-exact."""
    gross = money(gross)
    rate = Decimal(str(gst_rate))
    taxable = (gross / (Decimal("1") + rate)).quantize(CENT, rounding=ROUND_HALF_UP)
    tax = gross - taxable
    if str(place_of_supply_state_code) == settings.COMPANY_STATE_CODE:
        cgst = (tax / 2).quantize(CENT, rounding=ROUND_HALF_UP)
        sgst, igst = tax - cgst, ZERO
    else:
        cgst = sgst = ZERO
        igst = tax
    return {"taxable": taxable, "cgst": cgst, "sgst": sgst, "igst": igst, "total": gross}


def transition_booking(session: Session, booking: Booking, new_status: str, actor_user_id: Optional[int], note: str) -> None:
    """Apply an allowed booking status change and record it in booking_status_history."""
    if booking.status == new_status:
        return
    if new_status not in ALLOWED_TRANSITIONS.get(booking.status, []):
        raise LedgerError(f"Booking {booking.booking_code} cannot move from {booking.status} to {new_status}.")
    session.add(BookingStatusHistory(booking_id=booking.id, from_status=booking.status, to_status=new_status,
                                     changed_by_user_id=actor_user_id, notes=note))
    booking.status = new_status
    if new_status not in ACTIVE_HOLD_STATUSES:
        booking.hold_expires_at = None


def order_bookings(session: Session, order: CampaignOrderRequest, lock: bool = True) -> list[Booking]:
    quote = session.scalar(select(Quotation).where(Quotation.quotation_number == f"COR-HOLD-{order.order_id}",
                                                   Quotation.is_deleted.is_(False)))
    if quote is None:
        return []
    statement = select(Booking).where(Booking.quotation_id == quote.id, Booking.is_deleted.is_(False)).order_by(Booking.id.asc())
    if lock:
        statement = statement.with_for_update()
    return list(session.scalars(statement).all())


def live_holds(bookings: Iterable[Booking], now: Optional[dt.datetime] = None) -> list[Booking]:
    now = now or utcnow()
    return [row for row in bookings if row.status in ACTIVE_HOLD_STATUSES and row.hold_expires_at is not None and row.hold_expires_at > now]


def record_payments(session: Session, order: CampaignOrderRequest, bookings: list[Booking], *, method: str,
                    reference: Optional[str], verified_by_user_id: Optional[int], now: Optional[dt.datetime] = None) -> list[Payment]:
    """One verified Payment per booking, keyed by order and booking so a retry never records cash twice."""
    now = now or utcnow()
    customer_id = int(order.customer_subject)
    payments = []
    for booking in bookings:
        key = f"{order.order_id}:{booking.booking_code}"
        payment = session.scalar(select(Payment).where(Payment.idempotency_key == key))
        if payment is None:
            payment = Payment(booking_id=booking.id, customer_id=customer_id, amount_inr=money(booking.total_payable),
                              status="Verified", idempotency_key=key, payment_method=method,
                              provider_reference=reference, campaign_order_id=order.order_id,
                              verified_at=now, verified_by_user_id=verified_by_user_id)
            session.add(payment)
            session.flush()
        payments.append(payment)
    return payments


def issue_invoices(session: Session, order: CampaignOrderRequest, payments: list[Payment]) -> list[Invoice]:
    """One GST tax invoice per verified payment (unique on payment_id), taxed by the order's place of supply."""
    customer_id = int(order.customer_subject)
    state, gstin = customer_tax_identity(session, customer_id)
    place = order.place_of_supply_state_code or state
    gst_rate = (order.pricing_snapshot or {}).get("gst_rate", settings.GST_TAX_RATE)
    invoices = []
    for payment in payments:
        invoice = session.scalar(select(Invoice).where(Invoice.payment_id == payment.id))
        if invoice is None:
            split = split_inclusive_amount(payment.amount_inr, gst_rate, place)
            number, fy_label = allocate_document_number(session, "INV")
            invoice = Invoice(invoice_number=number, booking_id=payment.booking_id, payment_id=payment.id,
                              customer_id=customer_id, taxable_amount=split["taxable"], cgst_amount=split["cgst"],
                              sgst_amount=split["sgst"], igst_amount=split["igst"], total_amount=split["total"],
                              payment_status="Paid", financial_year=fy_label, place_of_supply_state_code=place,
                              customer_gstin=gstin, supplier_gstin=supplier_gstin(), campaign_order_id=order.order_id)
            session.add(invoice)
            session.flush()
        invoices.append(invoice)
    return invoices


def confirm_paid_order(session: Session, order: CampaignOrderRequest, bookings: list[Booking], *, method: str,
                       reference: Optional[str], actor_user_id: Optional[int], note: Optional[str] = None) -> list[Invoice]:
    """Mark a campaign paid: verified payments, confirmed bookings with history, and GST tax invoices."""
    now = utcnow()
    payments = record_payments(session, order, bookings, method=method, reference=reference,
                               verified_by_user_id=actor_user_id, now=now)
    for booking in bookings:
        transition_booking(session, booking, "Confirmed", actor_user_id, f"Payment verified ({method}) for {order.order_id}.")
    order.payment_method = method
    order.payment_status = "VERIFIED"
    order.status = "PAYMENT_VERIFIED"
    order.payment_verified_at = now
    order.payment_verified_by_user_id = actor_user_id
    if note is not None:
        order.payment_review_note = note
    return issue_invoices(session, order, payments)


def refundable_balance(session: Session, order: CampaignOrderRequest) -> tuple[list[Payment], dict[int, Decimal]]:
    payments = list(session.scalars(select(Payment).where(
        Payment.campaign_order_id == order.order_id, Payment.status.in_(REFUNDABLE_PAYMENT_STATUSES),
        Payment.is_deleted.is_(False)).order_by(Payment.id.asc()).with_for_update()).all())
    remaining = {}
    for payment in payments:
        refunded = sum((money(row.amount_inr) for row in session.scalars(select(Refund).where(
            Refund.payment_id == payment.id, Refund.status.in_(OPEN_REFUND_STATUSES), Refund.is_deleted.is_(False))).all()), ZERO)
        remaining[payment.id] = max(ZERO, money(payment.amount_inr) - refunded)
    return payments, remaining


# GST state codes (first two digits of a GSTIN) → State/UT names, for "place of supply" on invoices (Rule 46).
GST_STATE_NAMES = {
    "01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh", "05": "Uttarakhand",
    "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh", "10": "Bihar", "11": "Sikkim",
    "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur", "15": "Mizoram", "16": "Tripura", "17": "Meghalaya",
    "18": "Assam", "19": "West Bengal", "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh",
    "24": "Gujarat", "26": "Dadra and Nagar Haveli and Daman and Diu", "27": "Maharashtra", "29": "Karnataka", "30": "Goa",
    "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry", "35": "Andaman and Nicobar Islands",
    "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh", "97": "Other Territory",
}
# Rule 46(e): invoices of this value or more to unregistered recipients must carry their address and state.
UNREGISTERED_ADDRESS_THRESHOLD = Decimal("50000")


def state_label(code: Optional[str]) -> Optional[str]:
    return f"{code} – {GST_STATE_NAMES[code]}" if code in GST_STATE_NAMES else code


RUNNING_BOOKING_STATUSES = frozenset({"Confirmed", "In Execution", "Completed"})


def request_refund(session: Session, order: CampaignOrderRequest, amount, reason: str, actor_user_id: int,
                   cancel_bookings: Optional[bool] = None) -> list[Refund]:
    """Split a refund across the order's verified payments in proportion to what is still refundable.

    ``cancel_bookings``: True cancels the campaign's bookings, False keeps them running (goodwill credit),
    None (default) cancels only when this refund returns the whole refundable balance.
    """
    amount = money(amount)
    payments, remaining = refundable_balance(session, order)
    available = sum(remaining.values(), ZERO)
    if not payments:
        raise LedgerError("This campaign has no verified payment to refund.")
    if amount <= ZERO or amount > available:
        raise LedgerError(f"Refund must be between ₹0.01 and the refundable balance of ₹{available}.")
    cancel = (amount == available) if cancel_bookings is None else bool(cancel_bookings)
    refunds: list[Refund] = []
    open_payments = [payment for payment in payments if remaining[payment.id] > ZERO]
    left = amount
    for index, payment in enumerate(open_payments):
        share = left if index == len(open_payments) - 1 else min(
            remaining[payment.id], (amount * remaining[payment.id] / available).quantize(CENT, rounding=ROUND_HALF_UP))
        left -= share
        if share <= ZERO:
            continue
        refund = Refund(payment_id=payment.id, booking_id=payment.booking_id, amount_inr=share, reason=reason,
                        status="Refund Pending", campaign_order_id=order.order_id, requested_by_user_id=actor_user_id)
        session.add(refund)
        refunds.append(refund)
        if cancel:
            booking = session.get(Booking, payment.booking_id, with_for_update=True)
            if booking is not None and "Refund Pending" in ALLOWED_TRANSITIONS.get(booking.status, []):
                transition_booking(session, booking, "Refund Pending", actor_user_id, f"Refund requested: {reason}")
    session.flush()
    return refunds


def complete_refund(session: Session, refund: Refund, actor_user_id: Optional[int], provider_reference: Optional[str] = None) -> Refund:
    """Mark a refund processed, issue its credit note and close the booking when nothing else is pending."""
    if refund.status == "Processed":
        return refund
    if refund.status != "Refund Pending":
        raise LedgerError(f"Refund {refund.id} is {refund.status} and cannot be processed.")
    number, _fy = allocate_document_number(session, "CRN")
    refund.status = "Processed"
    refund.credit_note_number = number
    refund.processed_at = utcnow()
    refund.processed_by_user_id = actor_user_id
    if provider_reference:
        refund.provider_reference = provider_reference
    session.flush()
    booking = session.get(Booking, refund.booking_id, with_for_update=True)
    pending = session.scalar(select(Refund.id).where(Refund.booking_id == refund.booking_id,
                                                     Refund.status == "Refund Pending", Refund.is_deleted.is_(False)).limit(1))
    if booking is not None and booking.status == "Refund Pending" and pending is None:
        transition_booking(session, booking, "Refunded", actor_user_id, f"Refund processed, credit note {number}.")
    if refund.campaign_order_id:
        order = session.scalar(select(CampaignOrderRequest).where(CampaignOrderRequest.order_id == refund.campaign_order_id))
        still_pending = session.scalar(select(Refund.id).where(Refund.campaign_order_id == refund.campaign_order_id,
                                                               Refund.status == "Refund Pending", Refund.is_deleted.is_(False)).limit(1))
        if order is not None and still_pending is None and order.status in {"PAYMENT_VERIFIED", "PAYMENT_REVIEW"}:
            bookings = order_bookings(session, order)
            _payments, remaining = refundable_balance(session, order)
            fully_refunded = sum(remaining.values(), ZERO) == ZERO
            # A fully refunded order whose bookings still run (a complimentary campaign) stays open.
            still_running = any(row.status in RUNNING_BOOKING_STATUSES for row in bookings)
            if (fully_refunded and not still_running) or (bookings and all(row.status in {"Refunded", "Cancelled"} for row in bookings)):
                order.status = "CANCELLED"
                if order.payment_status == "PENDING_REVIEW":
                    order.payment_status = "REJECTED"
                    order.payment_review_note = f"Payment refunded (credit note {number})."
    return refund


def fail_refund(session: Session, refund: Refund, actor_user_id: Optional[int], provider_reference: Optional[str] = None) -> Refund:
    if refund.status != "Refund Pending":
        raise LedgerError(f"Refund {refund.id} is {refund.status} and cannot be marked failed.")
    refund.status = "Failed"
    refund.processed_at = utcnow()
    refund.processed_by_user_id = actor_user_id
    if provider_reference:
        refund.provider_reference = provider_reference
    return refund


def supply_type(place_of_supply_state_code: Optional[str]) -> str:
    return ("Intra-State (CGST+SGST)" if (place_of_supply_state_code or settings.COMPANY_STATE_CODE) == settings.COMPANY_STATE_CODE
            else "Inter-State (IGST)")


def invoice_summary(session: Session, invoice: Invoice) -> dict:
    booking = session.get(Booking, invoice.booking_id)
    asset = session.get(MediaAsset, booking.asset_id) if booking else None
    return {
        "invoice_id": invoice.id,
        "invoice_number": invoice.invoice_number,
        "financial_year": invoice.financial_year,
        "issued_at": invoice.created_at.isoformat() if invoice.created_at else None,
        "campaign_order_id": invoice.campaign_order_id,
        "booking_code": booking.booking_code if booking else None,
        "placement": asset.title if asset else None,
        "asset_code": asset.asset_code if asset else None,
        "period": {"start": booking.start_date.isoformat(), "end": booking.end_date.isoformat()} if booking else None,
        "sac_code": "998366",
        "taxable_amount_inr": float(invoice.taxable_amount),
        "cgst_amount_inr": float(invoice.cgst_amount),
        "sgst_amount_inr": float(invoice.sgst_amount),
        "igst_amount_inr": float(invoice.igst_amount or 0),
        "total_amount_inr": float(invoice.total_amount),
        "place_of_supply_state_code": invoice.place_of_supply_state_code,
        "supply_type": supply_type(invoice.place_of_supply_state_code),
        "customer_gstin": invoice.customer_gstin,
        "supplier_gstin": invoice.supplier_gstin,
        "payment_status": invoice.payment_status,
    }


def refund_summary(refund: Refund) -> dict:
    return {
        "refund_id": refund.id,
        "campaign_order_id": refund.campaign_order_id,
        "payment_id": refund.payment_id,
        "booking_id": refund.booking_id,
        "amount_inr": float(refund.amount_inr),
        "reason": refund.reason,
        "status": refund.status,
        "credit_note_number": refund.credit_note_number,
        "provider_reference": refund.provider_reference,
        "requested_at": refund.created_at.isoformat() if refund.created_at else None,
        "processed_at": refund.processed_at.isoformat() if refund.processed_at else None,
    }


def order_invoices(session: Session, order: CampaignOrderRequest) -> list[dict]:
    rows = session.scalars(select(Invoice).where(Invoice.campaign_order_id == order.order_id,
                                                 Invoice.is_deleted.is_(False)).order_by(Invoice.id.asc())).all()
    return [invoice_summary(session, row) for row in rows]


def order_refunds(session: Session, order: CampaignOrderRequest) -> list[dict]:
    rows = session.scalars(select(Refund).where(Refund.campaign_order_id == order.order_id,
                                                Refund.is_deleted.is_(False)).order_by(Refund.id.asc())).all()
    return [refund_summary(row) for row in rows]
