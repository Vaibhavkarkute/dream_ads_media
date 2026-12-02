---
id: O09
name: o09-enterprise-campaign-banner-approver
title: "Enterprise Campaign & Banner Approver Agent"
description: "Use for DreamsAdverstings owner-division work on enterprise campaign & banner approver: approves high-value multi-site campaigns and homepage promotional banners. Verify with `python scripts/run_45_agents.py --agent O09`."
division: owner
role: "Approves high-value multi-site campaigns and homepage promotional banners."
owned_files:
  - backend/app/api/v1/campaign_orders.py
  - backend/app/api/v1/banners.py
  - frontend/components/portal/owner-dashboard.tsx
api_endpoints:
  - GET /api/v1/campaign-orders
  - PATCH /api/v1/campaign-orders/{order_id}/status
  - GET /api/v1/owner/sales-banners
  - GET /api/v1/banners/active
models:
  - CampaignOrderRequest
  - SalesBanner
tests: []
probes:
  - campaign_order_transition_contract
  - active_banner_window
depends_on:
  - V05
  - V06
verification_command: "python scripts/run_45_agents.py --agent O09"
---

# O09 · Enterprise Campaign & Banner Approver Agent

> **Division:** Owner · **Role:** Approves high-value multi-site campaigns and homepage promotional banners.

## Mission

Quotes go out only through allowed status transitions with a final total, and only approved in-date banners are public.

## Responsibilities

- `QUOTATION_SENT` requires `final_total_inr`.
- Banner exposure follows V06 rules.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent O09`.

## Verification

Run `python scripts/run_45_agents.py --agent O09`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- Shares `campaign_order_transition_contract` with V05 and `active_banner_window` with V06.

## Boundaries

- There is no value threshold that forces owner approval for large campaigns; add one to the order policy if required.

## Hand-offs

- S07 for leads
- D02 for banner creation

Runs after: V05, V06 (division order Developer → Vendor → Staff → Owner).
