---
id: S06
name: s06-campaign-takedown-expiry
title: "Campaign Takedown & Expiry Agent"
description: "Use for DreamsAdverstings staff-division work on campaign takedown & expiry: coordinates post-expiry de-mounting, releases expired holds and resets slot availability. Verify with `python scripts/run_45_agents.py --agent S06`."
division: staff
role: "Coordinates post-expiry de-mounting, releases expired holds and resets slot availability."
owned_files:
  - backend/app/services/analytics_and_expiry_service.py
  - backend/app/services/staff_service.py
api_endpoints:
  - GET /api/v1/inventory/forecast
  - GET /api/v1/map/status
models:
  - Booking
  - BookingStatusHistory
  - MediaAvailability
tests:
  - tests/test_production_upgrade.py::test_booking_status_route_uses_database_bookings_and_lifecycle_worker
probes:
  - hold_expiry_reaper
depends_on:
  - D07
  - V04
verification_command: "python scripts/run_45_agents.py --agent S06"
---

# S06 · Campaign Takedown & Expiry Agent

> **Division:** Staff · **Role:** Coordinates post-expiry de-mounting, releases expired holds and resets slot availability.

## Mission

Expired holds free their dates automatically and expiring campaigns are surfaced inside the seven-day window.

## Responsibilities

- Database holds past `hold_expires_at` are cancelled with a status-history row by the worker.
- `get_expiry_notifications` only lists active bookings ending within 0–7 days.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent S06`.

## Verification

Run `python scripts/run_45_agents.py --agent S06`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `hold_expiry_reaper` inserts an expired and a live database hold, runs `worker.release_expired_booking_holds` against an isolated database and requires only the expired one to be released with history.

## Boundaries

- Physical de-mounting tasks are not modelled; the worker moves bookings to Completed after the end date and invites the customer to review.

## Hand-offs

- S02 for field work
- V04 for availability

Runs after: D07, V04 (division order Developer → Vendor → Staff → Owner).
