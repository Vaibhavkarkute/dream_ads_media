---
id: D07
name: d07-redis-queue-worker-lead
title: "Redis Queue & Worker Lead Agent"
description: "Use for DreamsAdverstings developer-division work on redis queue & worker lead: maintains `worker.py`, automation tasks and notification retry processing. Verify with `python scripts/run_45_agents.py --agent D07`."
division: developer
role: "Maintains `worker.py`, automation tasks and notification retry processing."
owned_files:
  - backend/app/workers/worker.py
  - backend/app/workers/automation_tasks.py
  - backend/app/services/notifications.py
api_endpoints:
  - POST /api/v1/automation/run-cycle
models:
  - BackgroundTaskFailure
  - UserSession
  - RefreshToken
  - OTPVerification
  - Booking
  - MessageDeliveryLog
tests:
  - tests/test_production_upgrade.py::test_booking_status_route_uses_database_bookings_and_lifecycle_worker
  - tests/test_production_upgrade.py::test_expired_checkout_holds_are_released_not_left_awaiting
probes:
  - worker_db_jobs
  - compose_worker_entrypoint
  - hold_expiry_reaper
depends_on:
  - D05
verification_command: "python scripts/run_45_agents.py --agent D07"
---

# D07 · Redis Queue & Worker Lead Agent

> **Division:** Developer · **Role:** Maintains `worker.py`, automation tasks and notification retry processing.

## Mission

Background jobs are correct against a real schema and the container entrypoint runs the right module.

## Responsibilities

- `release_expired_booking_holds` and `expire_auth_artifacts` work on the current schema.
- Compose `worker` services run `python -m app.workers.worker`.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent D07`.

## Verification

Run `python scripts/run_45_agents.py --agent D07`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `worker_db_jobs` runs both database jobs against an isolated database with expired and live sessions/OTPs.
- `compose_worker_entrypoint` checks both compose files start the worker module and that it imports.

## Boundaries

- Hold expiry, the booking lifecycle (Confirmed → In Execution → Completed) and T-7/T-1 reminders are durable and idempotent. A general-purpose outbox with leases and a dead-letter queue is still open (production audit P1).

## Hand-offs

- S06 for expiry
- V10 for notifications

Runs after: D05 (division order Developer → Vendor → Staff → Owner).
