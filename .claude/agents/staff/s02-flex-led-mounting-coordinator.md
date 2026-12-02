---
id: S02
name: s02-flex-led-mounting-coordinator
title: "Flex & LED Mounting Coordinator Agent"
description: "Use for DreamsAdverstings staff-division work on flex & led mounting coordinator: tracks flex installations and LED content scheduling through role permissions and proof of display. Verify with `python scripts/run_45_agents.py --agent S02`."
division: staff
role: "Tracks flex installations and LED content scheduling through role permissions and proof of display."
owned_files:
  - backend/app/services/staff_service.py
  - frontend/app/staff-portal/page.tsx
  - frontend/components/portal/staff-dashboard.tsx
api_endpoints:
  - GET /api/v1/staff/workspace
  - POST /api/v1/vendor/bookings/{booking_code}/proof
models:
  - CampaignExecution
  - ProofOfDisplay
  - LEDSlotBooking
tests:
  - tests/test_production_upgrade.py::test_prod_03_led_slot_capacity_partial_booking
probes:
  - field_role_permissions
  - led_slot_capacity
depends_on:
  - S01
  - V04
verification_command: "python scripts/run_45_agents.py --agent S02"
---

# S02 · Flex & LED Mounting Coordinator Agent

> **Division:** Staff · **Role:** Tracks flex installations and LED content scheduling through role permissions and proof of display.

## Mission

Field roles hold exactly the permissions their job needs: installers upload proof, LED operations manage slots, nobody in the field touches payments.

## Responsibilities

- `installation_staff` keeps `upload:proof_of_display` and `view:campaigns` only.
- `led_operations_manager` keeps `manage:led_slots` and no payment permissions.
- LED slot capacity stays exact (shared probe with V04).

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent S02`.

## Verification

Run `python scripts/run_45_agents.py --agent S02`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `field_role_permissions` asserts the field permission sets and that no field role can manage payments, invoices or refunds.

**Pytest cases owned**

- `tests/test_production_upgrade.py::test_prod_03_led_slot_capacity_partial_booking`

## Boundaries

- Installation scheduling, crew calendars and creative rotation playlists are not modelled.

## Hand-offs

- S03 for proof audit
- V05 for booking execution status

Runs after: S01, V04 (division order Developer → Vendor → Staff → Owner).
