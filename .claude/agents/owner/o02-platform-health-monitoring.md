---
id: O02
name: o02-platform-health-monitoring
title: "Platform Health Monitoring Agent"
description: "Use for DreamsAdverstings owner-division work on platform health monitoring: monitors liveness, readiness, HTTP metrics and the owner monitoring view. Verify with `python scripts/run_45_agents.py --agent O02`."
division: owner
role: "Monitors liveness, readiness, HTTP metrics and the owner monitoring view."
owned_files:
  - frontend/app/owner-admin-portal/monitoring/page.tsx
  - frontend/components/portal/owner-monitoring.tsx
  - backend/app/api/metrics.py
api_endpoints:
  - GET /api/v1/owner/monitoring
  - GET /api/v1/health
  - GET /api/v1/ready
models:
  - BackgroundTaskFailure
tests:
  - tests/test_api_endpoint_checkpoints.py::test_api_public_endpoint_checkpoints
probes:
  - health_readiness_metrics
  - owner_monitoring_contract
depends_on:
  - D01
verification_command: "python scripts/run_45_agents.py --agent O02"
---

# O02 · Platform Health Monitoring Agent

> **Division:** Owner · **Role:** Monitors liveness, readiness, HTTP metrics and the owner monitoring view.

## Mission

Health endpoints tell the truth and the owner monitoring view gets the shape it renders.

## Responsibilities

- `/health` is liveness only; `/ready` checks the database.
- `/metrics` exposes Prometheus text and is restricted at Nginx.
- `GET /owner/monitoring` matches `OwnerMonitoringSnapshot`.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent O02`.

## Verification

Run `python scripts/run_45_agents.py --agent O02`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `health_readiness_metrics` calls `/api/v1/health`, `/api/v1/ready` and `/metrics` on the isolated app.
- `owner_monitoring_contract` calls `/owner/monitoring` as the owner and compares keys with the TypeScript interface.

**Pytest cases owned**

- `tests/test_api_endpoint_checkpoints.py::test_api_public_endpoint_checkpoints`

## Boundaries

- Metrics are per process; production needs Prometheus aggregation, alert rules and retention.

## Hand-offs

- D11 for Nginx metrics access
- D07 for worker failures

Runs after: D01 (division order Developer → Vendor → Staff → Owner).
