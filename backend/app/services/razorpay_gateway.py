"""Razorpay adapter: order and refund creation plus checkout and webhook signature checks.

Nothing here keeps state. Payment, refund and webhook-event records live in the database (see ledger_service
and the webhook route), so duplicate deliveries are rejected across restarts and API replicas.
"""
from __future__ import annotations

import hashlib
import hmac
from decimal import Decimal
from typing import Any, Optional

from app.core.config import settings


class RazorpayNotConfigured(RuntimeError):
    """Online payments were requested but Razorpay keys are not configured."""


class RazorpayGatewayError(RuntimeError):
    """Razorpay rejected or failed a request."""


def online_payments_enabled() -> bool:
    return bool(settings.RAZORPAY_KEY_ID.strip() and settings.RAZORPAY_KEY_SECRET.strip())


def to_paise(amount_inr) -> int:
    return int((Decimal(str(amount_inr)) * 100).quantize(Decimal("1")))


def _client() -> Any:
    """Real Razorpay SDK client. Tests replace this function with a fake."""
    if not online_payments_enabled():
        raise RazorpayNotConfigured("Online payment is not configured for this environment.")
    import razorpay

    return razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))


def create_order(amount_inr, receipt: str, notes: Optional[dict] = None) -> dict:
    payload = {"amount": to_paise(amount_inr), "currency": "INR", "receipt": receipt[:40], "notes": notes or {}}
    try:
        order = _client().order.create(data=payload)
    except RazorpayNotConfigured:
        raise
    except Exception as exc:  # SDK raises several error types; never leak provider details to clients
        raise RazorpayGatewayError("Razorpay could not create the payment order.") from exc
    if not isinstance(order, dict) or not order.get("id"):
        raise RazorpayGatewayError("Razorpay returned an order without an id.")
    return order


def create_refund(razorpay_payment_id: str, amount_inr, notes: Optional[dict] = None) -> dict:
    try:
        refund = _client().payment.refund(razorpay_payment_id, {"amount": to_paise(amount_inr), "notes": notes or {}})
    except RazorpayNotConfigured:
        raise
    except Exception as exc:
        raise RazorpayGatewayError("Razorpay could not create the refund.") from exc
    if not isinstance(refund, dict) or not refund.get("id"):
        raise RazorpayGatewayError("Razorpay returned a refund without an id.")
    return refund


def checkout_signature(razorpay_order_id: str, razorpay_payment_id: str, secret: Optional[str] = None) -> str:
    key = (secret if secret is not None else settings.RAZORPAY_KEY_SECRET).encode("utf-8")
    return hmac.new(key, f"{razorpay_order_id}|{razorpay_payment_id}".encode("utf-8"), hashlib.sha256).hexdigest()


def verify_checkout_signature(razorpay_order_id: str, razorpay_payment_id: str, signature: str) -> bool:
    if not settings.RAZORPAY_KEY_SECRET or not signature:
        return False
    return hmac.compare_digest(checkout_signature(razorpay_order_id, razorpay_payment_id), signature)


def webhook_signature(raw_body: bytes, secret: Optional[str] = None) -> str:
    key = (secret if secret is not None else settings.RAZORPAY_WEBHOOK_SECRET).encode("utf-8")
    return hmac.new(key, raw_body, hashlib.sha256).hexdigest()


def verify_webhook_signature(raw_body: bytes, signature: Optional[str]) -> bool:
    """HMAC-SHA256 over the exact request bytes; a re-serialized JSON body would not verify."""
    if not settings.RAZORPAY_WEBHOOK_SECRET or not signature:
        return False
    return hmac.compare_digest(webhook_signature(raw_body), signature)
