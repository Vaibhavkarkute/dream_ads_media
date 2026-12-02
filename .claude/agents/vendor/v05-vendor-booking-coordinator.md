---
id: V05
name: v05-vendor-booking-coordinator
title: "Vendor Booking Coordinator Agent"
description: "Use for DreamsAdverstings vendor-division work on vendor booking coordinator: processes incoming campaign order requests, hold confirmations, active bookings and proof-of-display submissions for vendors. Verify with `python scripts/run_45_agents.py --agent V05`."
division: vendor
role: "Processes incoming campaign order requests, hold confirmations, active bookings and proof-of-display submissions for vendors."
owned_files:
  - backend/app/api/v1/campaign_orders.py
  - backend/app/api/v1/bookings.py
  - frontend/components/portal/vendor-dashboard.tsx
api_endpoints:
  - GET /api/v1/vendor/orders
  - GET /api/v1/vendor/dashboard
  - POST /api/v1/campaign-orders/{order_id}/hold
  - POST /api/v1/bookings/holds
  - POST /api/v1/bookings/{booking_id}/status
  - POST /api/v1/vendor/bookings/{booking_code}/proof
models:
  - CampaignOrderRequest
  - Booking
  - BookingStatusHistory
  - ProofOfDisplay
tests:
  - tests/test_api_endpoint_checkpoints.py::test_campaign_checkout_requires_quote_and_finance_verification
  - tests/test_api_endpoint_checkpoints.py::test_payment_review_keeps_dates_reserved_and_never_confirms_a_lapsed_hold
  - tests/test_marketplace.py::test_12_campaign_and_booking_status_transitions
  - tests/test_production_upgrade.py::test_booking_status_route_uses_database_bookings_and_lifecycle_worker
probes:
  - booking_transition_graph
  - campaign_order_transition_contract
depends_on:
  - V04
verification_command: "python scripts/run_45_agents.py --agent V05"
---

# V05 · Vendor Booking Coordinator Agent

> **Division:** Vendor · **Role:** Processes incoming campaign order requests, hold confirmations, active bookings and proof-of-display submissions for vendors.

## Mission

Bookings move only along the documented lifecycle and every UI action that changes a status uses a transition the API accepts.

## Responsibilities

- Keep `ALLOWED_TRANSITIONS` in `booking_engine.py` closed (every target is a valid status, terminal states have no exits).
- Submitted payments keep their media reserved for `PAYMENT_REVIEW_HOLD_HOURS` (default 72) and finance can never verify a lapsed or cancelled hold, so dates cannot be double-sold during review.
- Keep campaign order statuses used by the frontend (`IN_REVIEW`, `QUOTATION_SENT`) inside the API's allowed transition map.
- Proof uploads require the vendor to own an active booking and the object to exist in storage.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent V05`.
2. If the contract probe fails, the report shows which status string a component sends that the API rejects; fix the component or the transition map, not both blindly.

## Verification

Run `python scripts/run_45_agents.py --agent V05`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `booking_transition_graph` validates the booking state machine (closed, terminal states, Completed reachable from Draft).
- `campaign_order_transition_contract` checks that every status the staff/owner UI sends is accepted by `UpdateOrderStatus` and reachable in the API transition map.

**Pytest cases owned**

- `tests/test_api_endpoint_checkpoints.py::test_campaign_checkout_requires_quote_and_finance_verification`
- `tests/test_api_endpoint_checkpoints.py::test_payment_review_keeps_dates_reserved_and_never_confirms_a_lapsed_hold`
- `tests/test_marketplace.py::test_12_campaign_and_booking_status_transitions`

## Boundaries

- A campaign order is a priced request, not a confirmed booking; payment and reservation require the checkout/hold flow and finance review.
- Manual status changes (`POST /bookings/{booking_id}/status`) may only set In Execution, Completed or Cancelled; confirmation and refunds come from the payment and refund flows.

## Hand-offs

- S10 for checkout and payment review
- S02/S03 for execution proof

Runs after: V04 (division order Developer → Vendor → Staff → Owner).
