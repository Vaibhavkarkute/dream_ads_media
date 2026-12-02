import datetime as dt
import hashlib
import hmac
import secrets
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Dict, Set

from app.core.config import settings

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
REFUND_RESERVED_STATUSES = {"Refund Pending", "Processed", "Completed", "Refunded", "Succeeded"}


def _money(value, name: str) -> Decimal:
    """Normalize INR input to paise precision and reject non-finite/negative values."""
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{name} must be a valid INR amount.") from None
    if not amount.is_finite() or amount < ZERO:
        raise ValueError(f"{name} must be a finite, non-negative INR amount.")
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


class RazorpayPaymentService:
    """In-process payment adapter with exact INR arithmetic and refund limits.

    This is a development/demo adapter: its ledgers are volatile and must be
    replaced with persistent provider-backed records before live payments.
    """

    def __init__(self):
        self.orders: Dict[str, Dict] = {}
        self.booking_ledgers: Dict[str, Dict] = {}
        self.processed_payments: Set[str] = set()
        self.processed_webhooks: Set[str] = set()
        self.refunds: Dict[str, Dict] = {}

    def init_booking_ledger(self, booking_id: str, total_payable_inr: float) -> Dict:
        total = _money(total_payable_inr, "Booking total")
        if booking_id not in self.booking_ledgers:
            self.booking_ledgers[booking_id] = {
                "booking_id": booking_id,
                "total_payable_inr": float(total),
                "amount_paid_inr": 0.0,
                "outstanding_balance_inr": float(total),
                "payment_records": [],
                "reconciliation_status": "Pending",
            }
        elif _money(self.booking_ledgers[booking_id]["total_payable_inr"], "Booking total") != total:
            raise ValueError("Booking total cannot be changed after its payment ledger is initialized.")
        return self.booking_ledgers[booking_id]

    def create_order(
        self,
        booking_id: str,
        amount_inr: float,
        customer_id: str,
        total_booking_payable: float = 0.0,
        partial: bool = False,
    ) -> Dict:
        amount = _money(amount_inr, "Order amount")
        if amount <= ZERO:
            raise ValueError("Order amount must be greater than zero.")
        total = _money(total_booking_payable, "Booking total")
        ledger = self.init_booking_ledger(booking_id, total) if total > ZERO else self.booking_ledgers.get(booking_id)
        if ledger:
            outstanding = _money(ledger["outstanding_balance_inr"], "Outstanding balance")
            reserved = sum((
                _money(order["amount_inr"], "Existing order amount")
                for order in self.orders.values()
                if order["booking_id"] == booking_id and order["status"] == "created"
            ), ZERO)
            if amount + reserved > outstanding:
                raise ValueError("Order amount exceeds the remaining unreserved booking balance.")

        amount_paise = int((amount * 100).to_integral_exact())
        order_id = f"order_test_{secrets.token_hex(6)}"
        order = {
            "order_id": order_id,
            "booking_id": booking_id,
            "customer_id": customer_id,
            "amount_paise": amount_paise,
            "amount_inr": float(amount),
            "is_partial": partial,
            "currency": "INR",
            "mode": settings.RAZORPAY_MODE,
            "status": "created",
        }
        self.orders[order_id] = order
        return order

    @staticmethod
    def generate_payment_signature(order_id: str, payment_id: str, secret: str = settings.RAZORPAY_KEY_SECRET) -> str:
        payload = f"{order_id}|{payment_id}".encode("utf-8")
        return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()

    def verify_payment(self, order_id: str, payment_id: str, signature: str) -> Dict:
        if payment_id in self.processed_payments:
            raise ValueError(f"Duplicate payment reference rejected: {payment_id}")
        if order_id not in self.orders:
            raise KeyError(f"Order {order_id} not found")

        order = self.orders[order_id]
        if order["status"] != "created":
            raise ValueError(f"Order cannot be verified from status '{order['status']}'.")
        expected = self.generate_payment_signature(order_id, payment_id)
        if not hmac.compare_digest(expected, signature):
            order["status"] = "failed"
            if order["booking_id"] in self.booking_ledgers:
                self.booking_ledgers[order["booking_id"]]["payment_records"].append(
                    {"payment_id": payment_id, "order_id": order_id, "amount_inr": order["amount_inr"], "status": "Failed"}
                )
            raise PermissionError("Razorpay signature verification failed. Paid receipt generation blocked.")

        b_id = order["booking_id"]
        ledger = self.booking_ledgers.get(b_id) or self.init_booking_ledger(b_id, order["amount_inr"])
        order_amount = _money(order["amount_inr"], "Order amount")
        paid = _money(ledger["amount_paid_inr"], "Paid amount")
        total = _money(ledger["total_payable_inr"], "Booking total")
        if paid + order_amount > total:
            raise ValueError("Verified payment would exceed the booking total.")

        self.processed_payments.add(payment_id)
        order["status"] = "paid"
        order["payment_id"] = payment_id
        paid += order_amount
        outstanding = max(ZERO, total - paid)
        ledger["amount_paid_inr"] = float(paid)
        ledger["outstanding_balance_inr"] = float(outstanding)
        ledger["reconciliation_status"] = "Fully Reconciled" if outstanding == ZERO else "Partially Paid"
        ledger["payment_records"].append(
            {"payment_id": payment_id, "order_id": order_id, "amount_inr": float(order_amount), "status": "Verified", "created_at": dt.datetime.now(dt.timezone.utc).isoformat()}
        )
        return {
            "verified": True,
            "order_id": order_id,
            "payment_id": payment_id,
            "booking_id": b_id,
            "amount_inr": float(order_amount),
            "outstanding_balance_inr": float(outstanding),
            "reconciliation_status": ledger["reconciliation_status"],
        }

    def record_failed_payment(self, order_id: str, payment_id: str, reason: str) -> Dict:
        if order_id not in self.orders:
            raise KeyError(f"Order {order_id} not found")
        order = self.orders[order_id]
        if order["status"] == "paid":
            raise ValueError("A verified payment cannot be marked as failed.")
        order["status"] = "failed"
        b_id = order["booking_id"]
        if b_id in self.booking_ledgers:
            self.booking_ledgers[b_id]["payment_records"].append(
                {"payment_id": payment_id, "order_id": order_id, "amount_inr": order["amount_inr"], "status": "Failed", "reason": reason}
            )
        return {"order_id": order_id, "status": "failed", "receipt_allowed": False, "reason": reason}

    def verify_webhook(self, raw_body: bytes, header_signature: str, event_id: str) -> bool:
        from app.api.metrics import observe_webhook_result

        if event_id in self.processed_webhooks:
            raise ValueError(f"Duplicate webhook event ignored: {event_id}")
        expected = hmac.new(settings.RAZORPAY_WEBHOOK_SECRET.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, header_signature):
            observe_webhook_result(False)
            raise PermissionError("Invalid Razorpay webhook signature.")
        self.processed_webhooks.add(event_id)
        observe_webhook_result(True)
        return True

    def initiate_refund(self, payment_id: str, amount_inr: float, reason: str) -> Dict:
        if payment_id not in self.processed_payments:
            raise ValueError("Cannot refund an unverified or failed payment.")
        amount = _money(amount_inr, "Refund amount")
        if amount <= ZERO:
            raise ValueError("Refund amount must be greater than zero.")

        payment = next((
            record
            for ledger in self.booking_ledgers.values()
            for record in ledger["payment_records"]
            if record.get("payment_id") == payment_id and record.get("status") == "Verified"
        ), None)
        if payment is None:
            raise ValueError("Verified payment record is unavailable for refund reconciliation.")
        already_reserved = sum((
            _money(refund["amount_inr"], "Existing refund amount")
            for refund in self.refunds.values()
            if refund["payment_id"] == payment_id and refund["status"] in REFUND_RESERVED_STATUSES
        ), ZERO)
        payment_amount = _money(payment["amount_inr"], "Verified payment amount")
        if already_reserved + amount > payment_amount:
            raise ValueError("Refund amount exceeds the unrefunded verified payment balance.")

        refund_id = f"rfnd_test_{secrets.token_hex(5)}"
        record = {"refund_id": refund_id, "payment_id": payment_id, "amount_inr": float(amount), "reason": reason, "status": "Refund Pending"}
        self.refunds[refund_id] = record
        return record
