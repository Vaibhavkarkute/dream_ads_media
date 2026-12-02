---
id: V04
name: v04-slot-availability-calendar
title: "Slot Availability Calendar Agent"
description: "Use for DreamsAdverstings vendor-division work on slot availability calendar: syncs booked date ranges, vendor maintenance/blocked windows, LED slot capacity and the public availability summary. Verify with `python scripts/run_45_agents.py --agent V04`."
division: vendor
role: "Syncs booked date ranges, vendor maintenance/blocked windows, LED slot capacity and the public availability summary."
owned_files:
  - backend/app/services/booking_engine.py
  - frontend/components/marketplace/inventory-availability-summary.tsx
api_endpoints:
  - POST /api/v1/vendor/assets/{asset_id}/availability
  - GET /api/v1/map/status
  - GET /api/v1/inventory/forecast
  - GET /api/v1/map/pins
models:
  - MediaAvailability
  - LEDScreenConfig
  - LEDSlotBooking
  - Booking
tests:
  - tests/test_marketplace.py::test_07_booking_availability_check
  - tests/test_marketplace.py::test_08_concurrent_booking_requests_and_overlap_prevention
  - tests/test_production_upgrade.py::test_prod_03_led_slot_capacity_partial_booking
  - tests/test_production_upgrade.py::test_prod_04_maintenance_block_prevents_booking
  - tests/test_production_upgrade.py::test_live_database_listing_can_be_priced_requested_and_reserved
  - tests/test_production_upgrade.py::test_expired_checkout_holds_are_released_not_left_awaiting
probes:
  - booking_engine_overlap
  - led_slot_capacity
  - live_listing_resolution
depends_on:
  - V02
verification_command: "python scripts/run_45_agents.py --agent V04"
---

# V04 · Slot Availability Calendar Agent

> **Division:** Vendor · **Role:** Syncs booked date ranges, vendor maintenance/blocked windows, LED slot capacity and the public availability summary.

## Mission

No placement is ever double-sold: static faces hold one campaign per date range, LED screens never exceed their slot capacity, and maintenance blocks win.

## Responsibilities

- Keep `TransactionalBookingEngine.check_asset_availability` and `place_booking_hold` overlap-safe.
- Keep `LEDSlotCapacityEngine` capacity arithmetic exact for partial bookings.
- Keep `/map/status` counts derived from real booking dates rather than seed sequence numbers.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent V04`.
2. On failure, rerun the named pytest case with `-vv` from `backend/` and inspect the date boundaries (inclusive start and end).

## Verification

Run `python scripts/run_45_agents.py --agent V04`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `booking_engine_overlap` places a hold, proves an overlapping hold is rejected, a maintenance block rejects a booking, and the expiry reaper releases an expired hold.
- `led_slot_capacity` configures a screen and verifies partial reservations succeed until capacity and the next one fails.

**Pytest cases owned**

- `tests/test_marketplace.py::test_07_booking_availability_check`
- `tests/test_marketplace.py::test_08_concurrent_booking_requests_and_overlap_prevention`
- `tests/test_production_upgrade.py::test_prod_03_led_slot_capacity_partial_booking`
- `tests/test_production_upgrade.py::test_prod_04_maintenance_block_prevents_booking`

## Boundaries

- Holds lock the placement row and re-check overlaps in the same transaction; a concurrent PostgreSQL test shows exactly one of four racing holds wins. A database exclusion constraint on (asset, date range) would add a second line of defence.

## Hand-offs

- V05 for holds created from campaign orders
- S06 for post-expiry resets

Runs after: V02 (division order Developer → Vendor → Staff → Owner).
