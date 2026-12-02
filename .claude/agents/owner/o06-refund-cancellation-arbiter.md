---
id: O06
name: o06-refund-cancellation-arbiter
title: "Refund & Cancellation Arbiter Agent"
description: "Use for DreamsAdverstings owner-division work on refund & cancellation arbiter: enforces cancellation transitions and refund limits. Verify with `python scripts/run_45_agents.py --agent O06`."
division: owner
role: "Enforces cancellation transitions and refund limits."
owned_files:
  - backend/app/services/payment_service.py
  - backend/app/services/booking_engine.py
  - frontend/components/portal/finance-operations.tsx
api_endpoints:
  - POST /api/v1/bookings/{booking_id}/status
  - GET /api/v1/payments/refunds
  - POST /api/v1/payments/refunds
  - PATCH /api/v1/payments/refunds/{refund_id}
models:
  - Refund
  - Booking
  - Payment
tests:
  - tests/test_production_upgrade.py::test_refunds_cannot_exceed_verified_payment
  - tests/test_production_upgrade.py::test_partial_refund_issues_credit_note_and_reduces_collected_revenue
  - tests/test_production_upgrade.py::test_capture_after_lapsed_and_resold_hold_goes_to_review_then_refund
probes:
  - refund_guard
  - booking_transition_graph
depends_on:
  - V08
verification_command: "python scripts/run_45_agents.py --agent O06"
---

# O06 · Refund & Cancellation Arbiter Agent

> **Division:** Owner · **Role:** Enforces cancellation transitions and refund limits.

## Mission

Refunds never exceed verified money and cancellations follow the booking lifecycle.

## Responsibilities

- Refunds require a verified payment and cannot exceed the unrefunded balance.
- Only `Confirmed`, `In Execution` and `Cancelled` bookings can enter `Refund Pending`.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent O06`.

## Verification

Run `python scripts/run_45_agents.py --agent O06`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `refund_guard` verifies a payment, accepts a partial refund, rejects one that exceeds the remaining balance and rejects refunds of unknown payments.

**Pytest cases owned**

- `tests/test_production_upgrade.py::test_refunds_cannot_exceed_verified_payment`

## Boundaries

- Cancellation fee schedules are a business policy and are not modelled; finance enters the refund amount, capped at the verified, not-yet-refunded balance.

## Hand-offs

- O05 for approvals

Runs after: V08 (division order Developer → Vendor → Staff → Owner).
