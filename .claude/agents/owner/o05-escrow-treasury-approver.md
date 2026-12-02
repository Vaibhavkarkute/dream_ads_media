---
id: O05
name: o05-escrow-treasury-approver
title: "Escrow & Treasury Approver Agent"
description: "Use for DreamsAdverstings owner-division work on escrow & treasury approver: authorizes payment verification and keeps payout release behind proof-of-display and finance permissions. Verify with `python scripts/run_45_agents.py --agent O05`."
division: owner
role: "Authorizes payment verification and keeps payout release behind proof-of-display and finance permissions."
owned_files:
  - backend/app/services/payment_service.py
  - frontend/components/portal/owner-dashboard.tsx
api_endpoints:
  - GET /api/v1/campaign-orders/payment-review
  - PATCH /api/v1/campaign-orders/{order_id}/payment-review
  - GET /api/v1/owner/proofs
  - PATCH /api/v1/owner/proofs/{proof_id}/decision
models:
  - Payment
  - ProofOfDisplay
tests:
  - tests/test_api_endpoint_checkpoints.py::test_campaign_checkout_requires_quote_and_finance_verification
  - tests/test_api_endpoint_checkpoints.py::test_payment_review_keeps_dates_reserved_and_never_confirms_a_lapsed_hold
  - tests/test_production_upgrade.py::test_proof_of_display_review_queue
probes:
  - payment_review_permissions
depends_on:
  - V08
  - S03
verification_command: "python scripts/run_45_agents.py --agent O05"
---

# O05 · Escrow & Treasury Approver Agent

> **Division:** Owner · **Role:** Authorizes payment verification and keeps payout release behind proof-of-display and finance permissions.

## Mission

Only finance-authorised roles verify money, and proof of display is pending until reviewed.

## Responsibilities

- `manage:payments` is held only by owner, finance manager, accounts executive and the legacy admin/finance roles.
- New proofs are stored with `admin_approved=false`.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent O05`.

## Verification

Run `python scripts/run_45_agents.py --agent O05`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `payment_review_permissions` checks the permission holders and calls the payment-review queue as a sales executive (403) and as a finance manager (200).

**Pytest cases owned**

- `tests/test_api_endpoint_checkpoints.py::test_campaign_checkout_requires_quote_and_finance_verification`
- `tests/test_api_endpoint_checkpoints.py::test_payment_review_keeps_dates_reserved_and_never_confirms_a_lapsed_hold`

## Boundaries

- Proof approval is live; releasing a vendor payout after approval still needs a payout ledger and an approved policy.

## Hand-offs

- V08 for ledger arithmetic
- O06 for refunds

Runs after: V08, S03 (division order Developer → Vendor → Staff → Owner).
