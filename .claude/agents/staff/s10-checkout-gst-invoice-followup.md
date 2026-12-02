---
id: S10
name: s10-checkout-gst-invoice-followup
title: "Checkout & GST Invoice Follow-up Agent"
description: "Use for DreamsAdverstings staff-division work on checkout & gst invoice follow-up: tracks campaign checkout, offline and Razorpay payments, webhook settlement and GST tax invoice issue. Verify with `python scripts/run_45_agents.py --agent S10`."
division: staff
role: "Tracks campaign checkout, offline and Razorpay payments, webhook settlement and GST tax invoice issue."
owned_files:
  - frontend/components/portal/customer-order-card.tsx
  - backend/app/services/payment_service.py
  - backend/app/services/gst_billing_service.py
  - frontend/components/billing/tax-invoice.tsx
  - frontend/app/customer-portal/invoices/[id]/page.tsx
  - backend/app/services/ledger_service.py
  - backend/app/services/razorpay_gateway.py
  - backend/app/api/v1/payments.py
api_endpoints:
  - POST /api/v1/campaign-orders/{order_id}/checkout
  - GET /api/v1/campaign-orders/payment-review
  - PATCH /api/v1/campaign-orders/{order_id}/payment-review
  - GET /api/v1/payments/config
  - POST /api/v1/payments/razorpay/orders
  - POST /api/v1/payments/razorpay/verify
  - POST /api/v1/payments/razorpay/webhook
  - GET /api/v1/customer/invoices
  - GET /api/v1/customer/invoices/{invoice_id}
models:
  - CampaignOrderRequest
  - Invoice
  - GSTDocument
  - Payment
  - WebhookEvent
  - DocumentSequence
tests:
  - tests/test_api_endpoint_checkpoints.py::test_campaign_checkout_requires_quote_and_finance_verification
  - tests/test_api_endpoint_checkpoints.py::test_payment_review_keeps_dates_reserved_and_never_confirms_a_lapsed_hold
  - tests/test_production_upgrade.py::test_prod_06_atomic_fy_invoice_and_immutability
  - tests/test_production_upgrade.py::test_offline_verification_writes_payments_invoices_and_owner_revenue
  - tests/test_production_upgrade.py::test_registered_out_of_state_customer_is_invoiced_igst
  - tests/test_production_upgrade.py::test_online_payment_checkout_signature_and_webhook_are_idempotent
  - tests/test_production_upgrade.py::test_webhook_settles_without_browser_and_rejects_amount_mismatch
  - tests/test_production_upgrade.py::test_capture_after_lapsed_and_resold_hold_goes_to_review_then_refund
probes:
  - gst_document_sequence
  - razorpay_webhook_guard
  - durable_ledger_numbering
depends_on:
  - S08
  - V07
verification_command: "python scripts/run_45_agents.py --agent S10"
---

# S10 · Checkout & GST Invoice Follow-up Agent

> **Division:** Staff · **Role:** Tracks campaign checkout, offline and Razorpay payments, webhook settlement and GST tax invoice issue.

## Mission

Checkout only starts after a quote, finance verifies payment before anything counts, and tax documents are numbered once and never edited.

## Responsibilities

- Checkout requires `QUOTATION_SENT` and a final total.
- Payment review needs `manage:payments`.
- GST document numbers are sequential per type and issued invoices are immutable.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent S10`.

## Verification

Run `python scripts/run_45_agents.py --agent S10`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `gst_document_sequence` issues documents concurrently from threads and requires unique, gap-free numbers and immutable tax invoices.

**Pytest cases owned**

- `tests/test_api_endpoint_checkpoints.py::test_campaign_checkout_requires_quote_and_finance_verification`
- `tests/test_api_endpoint_checkpoints.py::test_payment_review_keeps_dates_reserved_and_never_confirms_a_lapsed_hold`
- `tests/test_production_upgrade.py::test_prod_06_atomic_fy_invoice_and_immutability`

## Boundaries

- Online payment needs Razorpay keys and the webhook configured (runbook); without keys the customer sees cash and bank transfer only.
- Tax invoices print from the customer portal (browser print to PDF); server-side PDF files are not generated.

## Hand-offs

- O05 for payment approval
- O07 for GST reconciliation

Runs after: S08, V07 (division order Developer → Vendor → Staff → Owner).
