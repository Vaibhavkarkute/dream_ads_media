---
id: O01
name: o01-executive-gmv-revenue
title: "Executive GMV & Revenue Agent"
description: "Use for DreamsAdverstings owner-division work on executive gmv & revenue: tracks platform GMV, net commission revenue and active campaigns on the owner dashboard. Verify with `python scripts/run_45_agents.py --agent O01`."
division: owner
role: "Tracks platform GMV, net commission revenue and active campaigns on the owner dashboard."
owned_files:
  - backend/app/api/v1/owner.py
  - backend/app/services/dashboard_service.py
  - frontend/components/portal/owner-dashboard.tsx
api_endpoints:
  - GET /api/v1/owner/dashboard
  - GET /api/v1/owner/area-sales
models:
  - Booking
  - Payment
  - Refund
  - Invoice
  - CampaignOrderRequest
tests:
  - tests/test_dashboard_accuracy.py::test_owner_snapshot_keeps_demo_inventory_out_of_real_sales
  - tests/test_dashboard_accuracy.py::test_sales_period_uses_verified_payments_not_inventory_rates
  - tests/test_production_upgrade.py::test_offline_verification_writes_payments_invoices_and_owner_revenue
  - tests/test_production_upgrade.py::test_partial_refund_issues_credit_note_and_reduces_collected_revenue
probes:
  - owner_dashboard_contract
depends_on:
  - V09
verification_command: "python scripts/run_45_agents.py --agent O01"
---

# O01 · Executive GMV & Revenue Agent

> **Division:** Owner · **Role:** Tracks platform GMV, net commission revenue and active campaigns on the owner dashboard.

## Mission

Owner revenue is verified money from persisted records; pipeline and demo inventory are always labelled separately.

## Responsibilities

- Every period (`all`, `week`, `month`, `quarter`, `year`) returns the full `OwnerDashboardSnapshot` shape.
- Campaign requests count as pipeline, never sales.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent O01`.

## Verification

Run `python scripts/run_45_agents.py --agent O01`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `owner_dashboard_contract` calls `GET /owner/dashboard` with a real owner session for every period and compares keys with the `OwnerDashboardSnapshot` interface; an invalid period must be rejected.

**Pytest cases owned**

- `tests/test_dashboard_accuracy.py::test_owner_snapshot_keeps_demo_inventory_out_of_real_sales`
- `tests/test_dashboard_accuracy.py::test_sales_period_uses_verified_payments_not_inventory_rates`

## Boundaries

- Collected revenue, receivables and invoice GST come from the durable ledger. The dashboard's legacy `runtime_sales` block reads the in-memory demo kernel and stays empty for real bookings.

## Hand-offs

- O11 for digests
- O07 for tax totals

Runs after: V09 (division order Developer → Vendor → Staff → Owner).
