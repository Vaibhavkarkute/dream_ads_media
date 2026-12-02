---
id: V11
name: v11-vendor-issue-review-responder
title: "Vendor Issue & Review Responder Agent"
description: "Use for DreamsAdverstings vendor-division work on vendor issue & review responder: tracks site issue reports, verified campaign reviews and rating rules. Verify with `python scripts/run_45_agents.py --agent V11`."
division: vendor
role: "Tracks site issue reports, verified campaign reviews and rating rules."
owned_files:
  - backend/app/services/qr_and_review_service.py
  - frontend/components/portal/issue-reporter.tsx
  - frontend/components/portal/booking-reviews.tsx
api_endpoints:
  - POST /api/v1/developer/issues
  - GET /api/v1/reviews
  - GET /api/v1/vendor/reviews
  - PATCH /api/v1/vendor/reviews/{review_id}/reply
  - POST /api/v1/bookings/{booking_id}/review
models:
  - DeveloperIssue
  - Testimonial
  - BookingReview
tests:
  - tests/test_production_upgrade.py::test_prod_08_qr_scan_and_completed_order_review
  - tests/test_api_endpoint_checkpoints.py::test_technical_issue_notifies_owner_and_developer
  - tests/test_production_upgrade.py::test_completed_booking_review_publishes_and_staff_can_hide_it
probes:
  - review_rules
depends_on:
  - V10
verification_command: "python scripts/run_45_agents.py --agent V11"
---

# V11 · Vendor Issue & Review Responder Agent

> **Division:** Vendor · **Role:** Tracks site issue reports, verified campaign reviews and rating rules.

## Mission

Only the customer of a completed booking can review it, once, with a 1–5 rating; site issues reach triage with a request ID.

## Responsibilities

- Keep review tenant, completion, duplicate and rating-range rules in `CompletedOrderReviewService`.
- Keep the issue reporter posting to a registered route with severity and request ID.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent V11`.

## Verification

Run `python scripts/run_45_agents.py --agent V11`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `review_rules` checks that reviews of non-completed bookings, other customers' bookings, duplicates and out-of-range ratings are rejected and a valid review is accepted.

**Pytest cases owned**

- `tests/test_production_upgrade.py::test_prod_08_qr_scan_and_completed_order_review`
- `tests/test_api_endpoint_checkpoints.py::test_technical_issue_notifies_owner_and_developer`

## Boundaries

- A vendor can post one public reply per review; changing it goes through support. Site issue reports still use the developer issue queue.

## Hand-offs

- S11 for moderation
- S05 for issue triage

Runs after: V10 (division order Developer → Vendor → Staff → Owner).
