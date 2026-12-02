---
id: S08
name: s08-customer-booking-concierge
title: "Customer Booking Concierge Agent"
description: "Use for DreamsAdverstings staff-division work on customer booking concierge: supports advertisers through inventory browsing, map filtering and the campaign order drawer. Verify with `python scripts/run_45_agents.py --agent S08`."
division: staff
role: "Supports advertisers through inventory browsing, map filtering and the campaign order drawer."
owned_files:
  - backend/app/api/v1/customer.py
  - frontend/components/portal/customer-dashboard.tsx
  - frontend/components/marketplace/campaign-order-drawer.tsx
  - frontend/components/marketplace/public-media-map.tsx
api_endpoints:
  - GET /api/v1/customer/profile
  - GET /api/v1/campaign-orders/mine
  - GET /api/v1/bookings/mine
  - POST /api/v1/campaign-orders
  - GET /api/v1/inventory
models:
  - CustomerProfile
  - CampaignOrderRequest
tests:
  - tests/test_marketplace.py::test_13_customer_data_isolation
  - tests/test_production_upgrade.py::test_live_database_listing_can_be_priced_requested_and_reserved
probes:
  - customer_scope_isolation
depends_on:
  - V05
verification_command: "python scripts/run_45_agents.py --agent S08"
---

# S08 · Customer Booking Concierge Agent

> **Division:** Staff · **Role:** Supports advertisers through inventory browsing, map filtering and the campaign order drawer.

## Mission

Customers reach their own data and nobody else's, and every customer UI call resolves to a live endpoint.

## Responsibilities

- Customer endpoints require `CUSTOMER` scope; vendor or staff tokens get 403.
- Campaign order creation is idempotent per key and returns server pricing.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent S08`.

## Verification

Run `python scripts/run_45_agents.py --agent S08`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `customer_scope_isolation` signs in a customer and a vendor in an isolated database: the customer reads its profile and empty order list, the vendor is refused.

**Pytest cases owned**

- `tests/test_marketplace.py::test_13_customer_data_isolation`

## Boundaries

- The public map is a schematic coordinate view, not a street-tile map.

## Hand-offs

- S09 for estimates
- S10 for checkout

Runs after: V05 (division order Developer → Vendor → Staff → Owner).
