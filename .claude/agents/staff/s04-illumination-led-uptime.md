---
id: S04
name: s04-illumination-led-uptime
title: "Illumination & LED Uptime Agent"
description: "Use for DreamsAdverstings staff-division work on illumination & led uptime: tracks night-lighting checks and LED screen uptime through the automation cycle and LED screen configuration. Verify with `python scripts/run_45_agents.py --agent S04`."
division: staff
role: "Tracks night-lighting checks and LED screen uptime through the automation cycle and LED screen configuration."
owned_files:
  - backend/app/services/staff_service.py
  - backend/app/workers/automation_tasks.py
api_endpoints:
  - POST /api/v1/automation/run-cycle
  - GET /api/v1/owner/monitoring
models:
  - LEDScreenConfig
  - BackgroundTaskFailure
tests: []
probes:
  - automation_cycle
depends_on:
  - D07
verification_command: "python scripts/run_45_agents.py --agent S04"
---

# S04 · Illumination & LED Uptime Agent

> **Division:** Staff · **Role:** Tracks night-lighting checks and LED screen uptime through the automation cycle and LED screen configuration.

## Mission

The automation cycle runs cleanly and every LED placement has a configured screen.

## Responsibilities

- `ProductionAutomationWorker.run_full_automation_cycle` completes without exceptions on the seed kernel.
- Every LED asset in inventory has an `LEDSlotCapacityEngine` screen configuration.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent S04`.

## Verification

Run `python scripts/run_45_agents.py --agent S04`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `automation_cycle` runs a full automation cycle on a fresh kernel and checks every LED seed asset has a configured screen.

## Boundaries

- There is no illumination-check or screen-uptime log model or device telemetry feed. Uptime reporting needs a data source (player heartbeat/CMS) before it can be shown.

## Hand-offs

- O02 for monitoring
- D07 for worker durability

Runs after: D07 (division order Developer → Vendor → Staff → Owner).
