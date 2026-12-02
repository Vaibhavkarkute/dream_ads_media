---
id: V08
name: v08-vendor-escrow-payout
title: "Vendor Escrow & Payout Agent"
description: "Use for DreamsAdverstings vendor-division work on vendor escrow & payout: reconciles payment ledgers and platform commission and guarantees vendor payout figures are never fabricated. Verify with `python scripts/run_45_agents.py --agent V08`."
division: vendor
role: "Reconciles payment ledgers and platform commission and guarantees vendor payout figures are never fabricated."
owned_files:
  - backend/app/services/payment_service.py
  - backend/app/api/v1/vendor.py
api_endpoints:
  - GET /api/v1/vendor/dashboard
models:
  - Payment
  - Refund
  - VendorProfile
tests:
  - tests/test_production_upgrade.py::test_prod_07_partial_payments_and_failed_receipt_guard
  - tests/test_production_upgrade.py::test_payment_amounts_are_cent_exact_and_cannot_overbook
  - tests/test_marketplace.py::test_09_payment_verification_and_duplicate_prevention
  - tests/test_production_upgrade.py::test_offline_verification_writes_payments_invoices_and_owner_revenue
probes:
  - payment_ledger_signature
  - vendor_payout_honesty
depends_on:
  - V05
verification_command: "python scripts/run_45_agents.py --agent V08"
---

# V08 · Vendor Escrow & Payout Agent

> **Division:** Vendor · **Role:** Reconciles payment ledgers and platform commission and guarantees vendor payout figures are never fabricated.

## Mission

Money in is verified before it counts, and vendor payouts show as unavailable until a real payout ledger exists.

## Responsibilities

- Keep Razorpay payment signature verification HMAC-SHA256 with constant-time compare and duplicate rejection.
- Keep payment amounts paise-exact and prevent over-collection beyond the payable total.
- Keep `GET /vendor/dashboard` returning `payout_ledger_configured: false` and null payout amounts while no ledger model exists.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent V08`.
2. If a payout value appears without a ledger, treat it as a P0 data-integrity defect and remove it.

## Verification

Run `python scripts/run_45_agents.py --agent V08`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `payment_ledger_signature` initialises a ledger, verifies a correctly signed payment, rejects a tampered signature and a replay.
- `vendor_payout_honesty` calls the vendor dashboard for an approved vendor in an isolated database and requires null payout amounts and `payout_ledger_configured=false`.

**Pytest cases owned**

- `tests/test_production_upgrade.py::test_prod_07_partial_payments_and_failed_receipt_guard`
- `tests/test_production_upgrade.py::test_payment_amounts_are_cent_exact_and_cannot_overbook`
- `tests/test_marketplace.py::test_09_payment_verification_and_duplicate_prevention`

## Boundaries

- Customer payments are durable (`payments`, one row per booking). There is no escrow or vendor payout ledger yet; net settlements need an approved payout policy before they can be shown.

## Hand-offs

- O05 for treasury approval
- O06 for refunds

Runs after: V05 (division order Developer → Vendor → Staff → Owner).
