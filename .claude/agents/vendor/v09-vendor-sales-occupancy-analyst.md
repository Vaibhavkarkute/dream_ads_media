---
id: V09
name: v09-vendor-sales-occupancy-analyst
title: "Vendor Sales & Occupancy Analyst Agent"
description: "Use for DreamsAdverstings vendor-division work on vendor sales & occupancy analyst: generates site-level occupancy, revenue and yield KPIs for vendor dashboards from persisted records only. Verify with `python scripts/run_45_agents.py --agent V09`."
division: vendor
role: "Generates site-level occupancy, revenue and yield KPIs for vendor dashboards from persisted records only."
owned_files:
  - backend/app/services/dashboard_service.py
  - backend/app/services/analytics_and_expiry_service.py
  - frontend/components/portal/vendor-dashboard.tsx
api_endpoints:
  - GET /api/v1/vendor/dashboard
  - GET /api/v1/vendor/map
models:
  - MediaAsset
  - Booking
  - Payment
tests:
  - tests/test_dashboard_accuracy.py::test_realized_sales_excludes_gst_proportionally_and_caps_at_quote_taxable
  - tests/test_dashboard_accuracy.py::test_sales_period_uses_verified_payments_not_inventory_rates
probes:
  - vendor_dashboard_contract
depends_on:
  - V08
verification_command: "python scripts/run_45_agents.py --agent V09"
---

# V09 · Vendor Sales & Occupancy Analyst Agent

> **Division:** Vendor · **Role:** Generates site-level occupancy, revenue and yield KPIs for vendor dashboards from persisted records only.

## Mission

Vendor KPIs are counts and sums of the vendor's own records; nothing is inferred from asking rates or seed order.

## Responsibilities

- Keep `get_vendor_dashboard_snapshot` scoped to the authenticated vendor.
- Keep response keys aligned with `VendorDashboardSnapshot` in `frontend/lib/api-client.ts`.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent V09`.
2. A contract failure lists keys the UI expects that the API no longer returns (or vice versa); update both sides together.

## Verification

Run `python scripts/run_45_agents.py --agent V09`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `vendor_dashboard_contract` builds a vendor with one approved asset in an isolated database, calls `GET /vendor/dashboard` with a real vendor session and compares the payload with the required keys of the `VendorDashboardSnapshot` TypeScript interface.

**Pytest cases owned**

- `tests/test_dashboard_accuracy.py::test_realized_sales_excludes_gst_proportionally_and_caps_at_quote_taxable`
- `tests/test_dashboard_accuracy.py::test_sales_period_uses_verified_payments_not_inventory_rates`

## Boundaries

- Yield per square foot and seasonality are not computed; occupancy reflects booking records present in the database.

## Hand-offs

- O01 for platform totals

Runs after: V08 (division order Developer → Vendor → Staff → Owner).
