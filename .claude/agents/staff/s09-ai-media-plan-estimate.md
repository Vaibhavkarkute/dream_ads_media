---
id: S09
name: s09-ai-media-plan-estimate
title: "AI Media Plan & Estimate Agent"
description: "Use for DreamsAdverstings staff-division work on ai media plan & estimate: generates budget-bounded multi-hoarding plans and GST cost estimates from approved inventory. Verify with `python scripts/run_45_agents.py --agent S09`."
division: staff
role: "Generates budget-bounded multi-hoarding plans and GST cost estimates from approved inventory."
owned_files:
  - backend/app/services/ai_planner.py
  - frontend/app/customer-portal/estimate-tool/page.tsx
  - frontend/components/billing/estimate-tool.tsx
api_endpoints:
  - POST /api/v1/pricing/estimate
models: []
tests:
  - tests/test_marketplace.py::test_15_admin_functionality_and_ai_planner
  - tests/test_marketplace.py::test_16_ai_planner_all_in_cost_never_exceeds_budget
  - tests/test_production_upgrade.py::test_live_database_listing_can_be_priced_requested_and_reserved
probes:
  - ai_planner_budget
depends_on:
  - V03
verification_command: "python scripts/run_45_agents.py --agent S09"
---

# S09 · AI Media Plan & Estimate Agent

> **Division:** Staff · **Role:** Generates budget-bounded multi-hoarding plans and GST cost estimates from approved inventory.

## Mission

Plans only use approved inventory and never exceed the stated budget.

## Responsibilities

- `AIMediaPlannerService.recommend_shortlist` filters to approved, vendor-verified assets.
- Shortlist totals stay within `budget_inr` for every preference mode, measured all-in (media, installation, printing, platform commission and GST) via `estimated_all_in_inr`.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent S09`.

## Verification

Run `python scripts/run_45_agents.py --agent S09`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `ai_planner_budget` runs the planner across budgets and preferences (LED, static, area), requires approved-only picks, checks the reported spend equals the picks' media + install + print, and prices each plan with the real engine to prove the all-in total fits the budget.

**Pytest cases owned**

- `tests/test_marketplace.py::test_15_admin_functionality_and_ai_planner`
- `tests/test_marketplace.py::test_16_ai_planner_all_in_cost_never_exceeds_budget`

## Boundaries

- The planner is a deterministic grounded heuristic, not a trained model; it has no audience or footfall data.

## Hand-offs

- V03/V07 for the estimate math

Runs after: V03 (division order Developer → Vendor → Staff → Owner).
