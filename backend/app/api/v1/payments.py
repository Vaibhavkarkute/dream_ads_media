"""Online payments (Razorpay), the signed webhook, and the finance refund queue.

Online and offline payments settle through the same durable ledger (``ledger_service``): verified ``payments``
rows, confirmed bookings and GST tax invoices. Webhook deliveries are de-duplicated by the provider event id in
``webhook_events`` (unique), so a replayed or concurrent delivery is never applied twice.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, condecimal
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.metrics import observe_webhook_result
from app.api.v1.campaign_orders import PAYMENT_OPERATIONS_ROLES, build_order_response, hold_details
from app.core.config import settings
from app.core.dependencies import require_permission, require_portal_scope
from app.db import get_db
from app.models.entities import Booking, CampaignOrderRequest, Refund, User, WebhookEvent
from app.services import ledger_service as ledger
from app.services import razorpay_gateway as gateway
from app.services.notifications import notify_roles, notify_user

router = APIRouter(prefix="/payments", tags=["payments"])

ID_PATTERN = r"^[A-Za-z0-9_]+$"
CONFLICTING_STATUSES = ["Confirmed", "In Execution", "Awaiting Approval", "Payment Pending"]


class RazorpayOrderBody(BaseModel):
    order_id: str = Field(min_length=4, max_length=32, pattern=r"^COR-[A-Z0-9]+$")


class RazorpayVerifyBody(BaseModel):
    order_id: str = Field(min_length=4, max_length=32, pattern=r"^COR-[A-Z0-9]+$")
    razorpay_order_id: str = Field(min_length=6, max_length=64, pattern=ID_PATTERN)
    razorpay_payment_id: str = Field(min_length=6, max_length=64, pattern=ID_PATTERN)
    razorpay_signature: str = Field(min_length=64, max_length=64, pattern=r"^[a-f0-9]{64}$")


class RefundRequestBody(BaseModel):
    order_id: str = Field(min_length=4, max_length=32, pattern=r"^COR-[A-Z0-9]+$")
    amount_inr: condecimal(gt=0, max_digits=14, decimal_places=2)
    reason: str = Field(min_length=5, max_length=1000)
    # None: cancel the bookings only when the refund returns the whole refundable balance.
    cancel_bookings: Optional[bool] = Field(default=None, description=(
        "true cancels the campaign's bookings, false keeps them running (goodwill credit), "
        "null/omitted cancels only for a refund of the whole refundable balance"))


class RefundDecisionBody(BaseModel):
    status: Literal["Processed", "Failed"]
    provider_reference: Optional[str] = Field(default=None, max_length=128, pattern=r"^[A-Za-z0-9._/-]*$")


def _own_order(session: Session, order_id: str, customer_subject: str) -> CampaignOrderRequest:
    order = session.scalar(select(CampaignOrderRequest).where(
        CampaignOrderRequest.order_id == order_id, CampaignOrderRequest.customer_subject == customer_subject,
        CampaignOrderRequest.is_deleted.is_(False)).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="Campaign request was not found.")
    return order


def _dates_still_free(session: Session, booking: Booking) -> bool:
    """A lapsed hold can still be honoured when nobody else has reserved the same placement and dates."""
    now = ledger.utcnow()
    clash = session.scalar(select(Booking.id).where(
        Booking.asset_id == booking.asset_id, Booking.id != booking.id, Booking.is_deleted.is_(False),
        Booking.start_date <= booking.end_date, Booking.end_date >= booking.start_date,
        Booking.status.in_(CONFLICTING_STATUSES),
        (Booking.hold_expires_at.is_(None) | (Booking.hold_expires_at > now)),
    ).limit(1))
    return clash is None


def apply_captured_payment(session: Session, order: CampaignOrderRequest, razorpay_payment_id: str) -> str:
    """Settle a captured Razorpay payment exactly once. Returns the outcome label."""
    if order.payment_status == "VERIFIED" or (order.razorpay_payment_id and order.razorpay_payment_id != razorpay_payment_id):
        if order.razorpay_payment_id == razorpay_payment_id:
            return "already_settled"
        notify_roles(session, PAYMENT_OPERATIONS_ROLES, event_type="payment_duplicate", title="Duplicate online payment",
                     body=f"{order.order_id}: Razorpay payment {razorpay_payment_id} was captured after this order was already "
                          f"paid ({order.razorpay_payment_id or order.payment_method}). Refund it from the Razorpay dashboard.")
        return "duplicate_payment"
    bookings = ledger.order_bookings(session, order)
    now = ledger.utcnow()
    order.razorpay_payment_id = razorpay_payment_id
    order.payment_method = "RAZORPAY"
    order.payment_reference = razorpay_payment_id
    order.payment_submitted_at = order.payment_submitted_at or now
    reserved = bool(bookings) and all(
        row.status == "Payment Pending" and ((row.hold_expires_at and row.hold_expires_at > now) or _dates_still_free(session, row))
        for row in bookings)
    customer_id = int(order.customer_subject)
    if reserved:
        invoices = ledger.confirm_paid_order(session, order, bookings, method="RAZORPAY", reference=razorpay_payment_id,
                                             actor_user_id=None, note=None)
        numbers = ", ".join(invoice.invoice_number for invoice in invoices)
        notify_user(session, customer_id, event_type="payment_update", title="Payment received — booking confirmed",
                    body=f"{order.order_id}: online payment received and the booking is confirmed. Tax invoice(s): {numbers}.")
        notify_roles(session, PAYMENT_OPERATIONS_ROLES, event_type="payment_received", title="Online payment received",
                     body=f"{order.order_id}: Razorpay payment {razorpay_payment_id} settled ₹{order.final_total_inr}; invoices {numbers}.")
        return "settled"
    if bookings:
        ledger.record_payments(session, order, bookings, method="RAZORPAY", reference=razorpay_payment_id, verified_by_user_id=None)
    order.payment_status = "PENDING_REVIEW"
    order.status = "PAYMENT_REVIEW"
    order.payment_review_note = ("Online payment was captured after the media hold lapsed and the dates are no longer reserved. "
                                 "Finance will re-confirm availability or refund the payment.")
    notify_roles(session, PAYMENT_OPERATIONS_ROLES, event_type="payment_review", title="Captured payment needs review",
                 body=f"{order.order_id}: Razorpay payment {razorpay_payment_id} arrived after the hold lapsed. "
                      "Re-confirm availability with the customer or issue a refund from the refunds queue.")
    notify_user(session, customer_id, event_type="payment_update", title="Payment received — finance review",
                body=f"{order.order_id}: we received your payment after the reservation window closed. Finance will contact you.")
    return "needs_review"


@router.get("/config")
def payment_config(user=Depends(require_portal_scope("CUSTOMER"))):
    enabled = gateway.online_payments_enabled()
    return {"online_payments_enabled": enabled, "razorpay_key_id": settings.RAZORPAY_KEY_ID if enabled else None,
            "currency": "INR", "mode": settings.RAZORPAY_MODE, "offline_methods": ["CASH", "BANK_TRANSFER"],
            "hold_minutes_for_online_payment": settings.ONLINE_PAYMENT_HOLD_MINUTES}


@router.post("/razorpay/orders", status_code=status.HTTP_201_CREATED)
def create_razorpay_order(payload: RazorpayOrderBody, user=Depends(require_portal_scope("CUSTOMER")),
                          session: Session = Depends(get_db)):
    if not gateway.online_payments_enabled():
        raise HTTPException(status_code=503, detail="Online payment is not available yet. Use cash or bank transfer checkout.")
    order = _own_order(session, payload.order_id, str(user["sub"]))
    if order.status != "QUOTATION_SENT" or order.final_total_inr is None or order.payment_status not in {"NOT_STARTED", "REJECTED"}:
        raise HTTPException(status_code=409, detail="Online payment opens after the team sends a final quote and before any payment is submitted.")
    bookings = ledger.order_bookings(session, order)
    holds = ledger.live_holds(bookings)
    if not holds or len(holds) != len(order.items_snapshot):
        raise HTTPException(status_code=409, detail="Reserve the quoted media for 15 minutes before paying online.")
    if not (order.razorpay_order_id and order.payment_method == "RAZORPAY"):
        try:
            provider_order = gateway.create_order(order.final_total_inr, receipt=order.order_id,
                                                  notes={"campaign_order_id": order.order_id})
        except gateway.RazorpayGatewayError as exc:
            session.rollback()
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        order.razorpay_order_id = provider_order["id"]
        order.payment_method = "RAZORPAY"
        hold_until = ledger.utcnow() + dt.timedelta(minutes=settings.ONLINE_PAYMENT_HOLD_MINUTES)
        for booking in holds:
            if booking.status == "Awaiting Approval":
                ledger.transition_booking(session, booking, "Payment Pending", int(user["sub"]),
                                          f"Online payment started for {order.order_id}.")
            booking.hold_expires_at = max(booking.hold_expires_at, hold_until)
    session.commit()
    customer = session.get(User, int(user["sub"]))
    return {"order_id": order.order_id, "razorpay_order_id": order.razorpay_order_id,
            "amount_paise": gateway.to_paise(order.final_total_inr), "currency": "INR",
            "key_id": settings.RAZORPAY_KEY_ID, "merchant_name": settings.COMPANY_LEGAL_NAME,
            "prefill": {"name": customer.full_name if customer else "", "email": customer.email if customer else "",
                        "contact": customer.phone if customer and customer.phone else ""},
            **hold_details(session, order)}


@router.post("/razorpay/verify")
def verify_razorpay_payment(payload: RazorpayVerifyBody, user=Depends(require_portal_scope("CUSTOMER")),
                            session: Session = Depends(get_db)):
    order = _own_order(session, payload.order_id, str(user["sub"]))
    if not order.razorpay_order_id or order.razorpay_order_id != payload.razorpay_order_id:
        raise HTTPException(status_code=409, detail="This payment does not belong to the campaign's online order.")
    if not gateway.verify_checkout_signature(payload.razorpay_order_id, payload.razorpay_payment_id, payload.razorpay_signature):
        raise HTTPException(status_code=400, detail="Payment signature could not be verified. No booking was confirmed.")
    outcome = apply_captured_payment(session, order, payload.razorpay_payment_id)
    session.commit()
    session.refresh(order)
    return {**build_order_response(order), **hold_details(session, order), "outcome": outcome,
            "invoices": ledger.order_invoices(session, order)}


def _event_entity(event: dict, kind: str) -> dict:
    return ((event.get("payload") or {}).get(kind) or {}).get("entity") or {}


def _apply_webhook_event(session: Session, event: dict) -> str:
    kind = str(event.get("event", ""))
    if kind in {"payment.captured", "order.paid"}:
        payment = _event_entity(event, "payment")
        razorpay_order_id = payment.get("order_id") or _event_entity(event, "order").get("id")
        order = session.scalar(select(CampaignOrderRequest).where(
            CampaignOrderRequest.razorpay_order_id == razorpay_order_id).with_for_update()) if razorpay_order_id else None
        if order is None or not payment.get("id"):
            return "ignored"
        if int(payment.get("amount") or 0) != gateway.to_paise(order.final_total_inr):
            raise ledger.LedgerError(f"Captured amount {payment.get('amount')} paise does not match {order.order_id}.")
        return apply_captured_payment(session, order, str(payment["id"]))
    if kind == "payment.failed":
        payment = _event_entity(event, "payment")
        order = session.scalar(select(CampaignOrderRequest).where(
            CampaignOrderRequest.razorpay_order_id == payment.get("order_id"))) if payment.get("order_id") else None
        if order is None:
            return "ignored"
        reason = str(payment.get("error_description") or "The bank declined the payment.")[:300]
        notify_user(session, int(order.customer_subject), event_type="payment_update", title="Online payment failed",
                    body=f"{order.order_id}: {reason} You can retry while the media hold is active.")
        return "failure_recorded"
    if kind in {"refund.processed", "refund.failed"}:
        refund_entity = _event_entity(event, "refund")
        rows = session.scalars(select(Refund).where(Refund.provider_reference == refund_entity.get("id"),
                                                    Refund.status == "Refund Pending").with_for_update()).all() if refund_entity.get("id") else []
        for row in rows:
            if kind == "refund.processed":
                ledger.complete_refund(session, row, actor_user_id=None)
            else:
                ledger.fail_refund(session, row, actor_user_id=None)
        return "refunds_updated" if rows else "ignored"
    return "ignored"


def _process_webhook(session: Session, raw_body: bytes, signature: Optional[str], event_id: Optional[str]) -> dict:
    if not gateway.verify_webhook_signature(raw_body, signature):
        observe_webhook_result(False)
        raise HTTPException(status_code=400, detail="Invalid webhook signature.")
    observe_webhook_result(True)
    if not event_id or len(event_id) > 128:
        raise HTTPException(status_code=400, detail="Missing X-Razorpay-Event-Id header.")
    try:
        event = json.loads(raw_body)
    except ValueError:
        raise HTTPException(status_code=400, detail="Webhook body is not valid JSON.") from None
    digest = hashlib.sha256(raw_body).hexdigest()
    if session.scalar(select(WebhookEvent.id).where(WebhookEvent.event_id == event_id)) is not None:
        return {"status": "duplicate", "event_id": event_id}
    record = WebhookEvent(provider="razorpay", event_id=event_id, payload_sha256=digest, status="Received")
    session.add(record)
    try:
        session.flush()
    except IntegrityError:  # a concurrent delivery of the same event won the insert
        session.rollback()
        return {"status": "duplicate", "event_id": event_id}
    try:
        outcome = _apply_webhook_event(session, event)
        record.status = "Ignored" if outcome == "ignored" else "Processed"
        record.processed_at = ledger.utcnow()
        record.error_message = None if outcome != "ignored" else f"No matching record for {event.get('event')}"
        session.commit()
        return {"status": record.status.lower(), "event_id": event_id, "outcome": outcome}
    except ledger.LedgerError as exc:
        session.rollback()
        session.add(WebhookEvent(provider="razorpay", event_id=event_id, payload_sha256=digest, status="Failed",
                                 processed_at=ledger.utcnow(), error_message=str(exc)[:1000]))
        notify_roles(session, PAYMENT_OPERATIONS_ROLES, event_type="webhook_failed", title="Payment webhook needs attention",
                     body=f"Razorpay event {event_id} ({event.get('event')}) was not applied: {exc}")
        session.commit()
        return {"status": "failed", "event_id": event_id}


@router.post("/razorpay/webhook")
async def razorpay_webhook(request: Request, session: Session = Depends(get_db)):
    """Public endpoint called by Razorpay. Authenticity comes from the HMAC signature, not a session."""
    raw_body = await request.body()
    return await run_in_threadpool(_process_webhook, session, raw_body,
                                   request.headers.get("X-Razorpay-Signature"), request.headers.get("X-Razorpay-Event-Id"))


@router.get("/refunds")
def list_refunds(status_filter: Optional[Literal["Refund Pending", "Processed", "Failed"]] = Query(default=None, alias="status"),
                 user=Depends(require_permission("manage:refunds")), session: Session = Depends(get_db)):
    statement = select(Refund).where(Refund.is_deleted.is_(False)).order_by(Refund.created_at.desc()).limit(200)
    if status_filter:
        statement = statement.where(Refund.status == status_filter)
    return [ledger.refund_summary(row) for row in session.scalars(statement).all()]


@router.post("/refunds", status_code=status.HTTP_201_CREATED)
def request_refund(payload: RefundRequestBody, user=Depends(require_permission("manage:refunds")),
                   session: Session = Depends(get_db)):
    order = session.scalar(select(CampaignOrderRequest).where(
        CampaignOrderRequest.order_id == payload.order_id, CampaignOrderRequest.is_deleted.is_(False)).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="Campaign request was not found.")
    try:
        refunds = ledger.request_refund(session, order, payload.amount_inr, payload.reason.strip(), int(user["sub"]),
                                        cancel_bookings=payload.cancel_bookings)
    except ledger.LedgerError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    provider = "manual"
    if order.payment_method == "RAZORPAY" and order.razorpay_payment_id and gateway.online_payments_enabled():
        try:
            provider_refund = gateway.create_refund(order.razorpay_payment_id, payload.amount_inr,
                                                    notes={"campaign_order_id": order.order_id})
        except gateway.RazorpayGatewayError as exc:
            session.rollback()
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        provider = "razorpay"
        for refund in refunds:
            refund.provider_reference = provider_refund["id"]
        if provider_refund.get("status") == "processed":
            for refund in refunds:
                ledger.complete_refund(session, refund, int(user["sub"]))
    notify_user(session, int(order.customer_subject), event_type="refund_update", title="Refund initiated",
                body=f"{order.order_id}: a refund of ₹{payload.amount_inr} was initiated. Reason: {payload.reason.strip()}")
    session.commit()
    return {"order_id": order.order_id, "provider": provider, "refunds": [ledger.refund_summary(row) for row in refunds]}


@router.patch("/refunds/{refund_id}")
def decide_refund(refund_id: int, payload: RefundDecisionBody, user=Depends(require_permission("manage:refunds")),
                  session: Session = Depends(get_db)):
    refund = session.scalar(select(Refund).where(Refund.id == refund_id, Refund.is_deleted.is_(False)).with_for_update())
    if refund is None:
        raise HTTPException(status_code=404, detail="Refund was not found.")
    try:
        if payload.status == "Processed":
            ledger.complete_refund(session, refund, int(user["sub"]), payload.provider_reference)
        else:
            ledger.fail_refund(session, refund, int(user["sub"]), payload.provider_reference)
    except ledger.LedgerError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    order = session.scalar(select(CampaignOrderRequest).where(CampaignOrderRequest.order_id == refund.campaign_order_id)) if refund.campaign_order_id else None
    if order is not None and payload.status == "Processed":
        notify_user(session, int(order.customer_subject), event_type="refund_update", title="Refund processed",
                    body=f"{order.order_id}: ₹{refund.amount_inr} refunded. Credit note {refund.credit_note_number}.")
    session.commit()
    return ledger.refund_summary(refund)
