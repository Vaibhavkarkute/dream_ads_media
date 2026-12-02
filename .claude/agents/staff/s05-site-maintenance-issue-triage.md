---
id: S05
name: s05-site-maintenance-issue-triage
title: "Site Maintenance & Issue Triage Agent"
description: "Use for DreamsAdverstings staff-division work on site maintenance & issue triage: logs structural/electrical issues reported via portals, tracks resolution and blocks affected inventory. Verify with `python scripts/run_45_agents.py --agent S05`."
division: staff
role: "Logs structural/electrical issues reported via portals, tracks resolution and blocks affected inventory."
owned_files:
  - frontend/components/portal/issue-reporter.tsx
  - backend/app/services/staff_service.py
api_endpoints:
  - POST /api/v1/developer/issues
  - GET /api/v1/developer/issues
  - PATCH /api/v1/developer/issues/{issue_id}
  - POST /api/v1/vendor/assets/{asset_id}/availability
models:
  - DeveloperIssue
  - SupportTicket
  - MediaAvailability
tests:
  - tests/test_api_endpoint_checkpoints.py::test_technical_issue_notifies_owner_and_developer
probes:
  - issue_intake_flow
  - booking_engine_overlap
depends_on:
  - V04
verification_command: "python scripts/run_45_agents.py --agent S05"
---

# S05 · Site Maintenance & Issue Triage Agent

> **Division:** Staff · **Role:** Logs structural/electrical issues reported via portals, tracks resolution and blocks affected inventory.

## Mission

Every reported problem is persisted, routed to triage and can be resolved; a broken site can be blocked from sale.

## Responsibilities

- Any authenticated account can file an issue; only developer/owner can triage it.
- Issue status follows `open → triaged → in_progress → blocked → resolved`.
- Vendors block a damaged face with an availability window of status `Blocked`.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent S05`.

## Verification

Run `python scripts/run_45_agents.py --agent S05`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `issue_intake_flow` files an issue as a customer, confirms owner/developer notifications, checks the customer cannot list the queue (403), and resolves it as a developer.

**Pytest cases owned**

- `tests/test_api_endpoint_checkpoints.py::test_technical_issue_notifies_owner_and_developer`

## Boundaries

- Issues use the developer issue queue; there is no separate field-maintenance work order with SLA timers.

## Hand-offs

- D02 for the issue queue
- V04 for blocked windows

Runs after: V04 (division order Developer → Vendor → Staff → Owner).
