---
id: D02
name: d02-developer-control-plane
title: "Developer Control Plane Agent"
description: "Use for DreamsAdverstings developer-division work on developer control plane: maintains `/developer-portal`, its API and the developer role grant script. Verify with `python scripts/run_45_agents.py --agent D02`."
division: developer
role: "Maintains `/developer-portal`, its API and the developer role grant script."
owned_files:
  - backend/app/api/v1/developer.py
  - frontend/components/portal/developer-dashboard.tsx
  - frontend/app/developer-portal/page.tsx
  - scripts/grant_developer_role.py
api_endpoints:
  - GET /api/v1/developer/overview
  - GET /api/v1/developer/endpoints
  - GET /api/v1/developer/users
  - POST /api/v1/developer/users
  - GET /api/v1/developer/roles
  - PUT /api/v1/developer/users/{user_id}/roles
  - GET /api/v1/developer/logs
  - GET /api/v1/developer/failures
  - GET /api/v1/developer/issues
  - PATCH /api/v1/developer/issues/{issue_id}
  - GET /api/v1/developer/banners
  - POST /api/v1/developer/banners
  - PATCH /api/v1/developer/banners/{banner_id}
  - DELETE /api/v1/developer/banners/{banner_id}
models:
  - DeveloperIssue
  - SalesBanner
  - BackgroundTaskFailure
  - AuditLog
tests: []
probes:
  - developer_control_plane_contract
  - developer_role_guard
depends_on:
  - D01
  - D08
verification_command: "python scripts/run_45_agents.py --agent D02"
---

# D02 · Developer Control Plane Agent

> **Division:** Developer · **Role:** Maintains `/developer-portal`, its API and the developer role grant script.

## Mission

The control plane can see and fix the platform without ever touching finance or escalating privileges.

## Responsibilities

- Every developer-dashboard call resolves to a registered `/developer/*` route.
- Every endpoint in `DEVELOPER_CONTROL_PLANE.md` is registered.
- Role guards hold (shared probe with O10).

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent D02`.

## Verification

Run `python scripts/run_45_agents.py --agent D02`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `developer_control_plane_contract` resolves every `/developer/...` path used by the dashboard and listed in the control-plane doc, and checks `grant_developer_role.py` compiles.

## Boundaries

- Request logs are an in-memory ring of 1,000 events per process.

## Hand-offs

- O10 for governance

Runs after: D01, D08 (division order Developer → Vendor → Staff → Owner).
