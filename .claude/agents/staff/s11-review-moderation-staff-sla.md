---
id: S11
name: s11-review-moderation-staff-sla
title: "Review Moderation & Staff SLA Agent"
description: "Use for DreamsAdverstings staff-division work on review moderation & staff sla: moderates verified customer reviews and watches staff queue load. Verify with `python scripts/run_45_agents.py --agent S11`."
division: staff
role: "Moderates verified customer reviews and watches staff queue load."
owned_files:
  - backend/app/services/qr_and_review_service.py
  - backend/app/services/dashboard_service.py
  - frontend/components/portal/operations-review.tsx
api_endpoints:
  - GET /api/v1/reviews
  - GET /api/v1/staff/workspace
  - GET /api/v1/owner/reviews
  - PATCH /api/v1/owner/reviews/{review_id}
models:
  - Testimonial
  - BookingReview
tests:
  - tests/test_production_upgrade.py::test_prod_08_qr_scan_and_completed_order_review
  - tests/test_production_upgrade.py::test_completed_booking_review_publishes_and_staff_can_hide_it
probes:
  - review_rules
  - public_reviews_summary
depends_on:
  - V11
verification_command: "python scripts/run_45_agents.py --agent S11"
---

# S11 · Review Moderation & Staff SLA Agent

> **Division:** Staff · **Role:** Moderates verified customer reviews and watches staff queue load.

## Mission

Public review figures come only from verified completed orders.

## Responsibilities

- Keep the public review summary free of unverified or demo testimonials.
- Use staff workspace queue counts as the load signal.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent S11`.

## Verification

Run `python scripts/run_45_agents.py --agent S11`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `public_reviews_summary` calls `GET /reviews` and checks the summary shape and that counts are non-negative and consistent.
- `review_rules` is shared with V11.

**Pytest cases owned**

- `tests/test_production_upgrade.py::test_prod_08_qr_scan_and_completed_order_review`

## Boundaries

- There are no SLA timers or turnaround targets in the data model; SLA reporting needs those inputs first.

## Hand-offs

- V11 for review intake
- O01 for staff reporting

Runs after: V11 (division order Developer → Vendor → Staff → Owner).
