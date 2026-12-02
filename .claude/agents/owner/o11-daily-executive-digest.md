---
id: O11
name: o11-daily-executive-digest
title: "Daily Executive Digest Agent"
description: "Use for DreamsAdverstings owner-division work on daily executive digest: delivers daily KPI digests and urgent escalations to owner notifications. Verify with `python scripts/run_45_agents.py --agent O11`."
division: owner
role: "Delivers daily KPI digests and urgent escalations to owner notifications."
owned_files:
  - backend/app/services/messaging_service.py
  - backend/app/services/notifications.py
  - backend/app/workers/automation_tasks.py
api_endpoints:
  - POST /api/v1/automation/run-cycle
  - GET /api/v1/notifications/mine
models:
  - Notification
tests: []
probes:
  - owner_digest
depends_on:
  - O01
  - V10
verification_command: "python scripts/run_45_agents.py --agent O11"
---

# O11 · Daily Executive Digest Agent

> **Division:** Owner · **Role:** Delivers daily KPI digests and urgent escalations to owner notifications.

## Mission

The owner digest is generated from current state every cycle, without fabricated numbers.

## Responsibilities

- `generate_daily_owner_digest` returns a complete, numeric digest.
- Only the owner can trigger `/automation/run-cycle`.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent O11`.

## Verification

Run `python scripts/run_45_agents.py --agent O11`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `owner_digest` generates a digest on a fresh kernel, checks numeric fields, and calls `/automation/run-cycle` as a non-owner (403) and as the owner (200).

## Boundaries

- Digest delivery to WhatsApp/email needs provider credentials; in-app notifications work without them.

## Hand-offs

- O01 for KPIs
- D07 for scheduling

Runs after: O01, V10 (division order Developer → Vendor → Staff → Owner).
