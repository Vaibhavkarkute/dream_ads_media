---
id: D04
name: d04-typescript-api-client-sync
title: "TypeScript API Client Sync Agent"
description: "Use for DreamsAdverstings developer-division work on typescript api client sync: keeps `lib/api-client.ts` and `types/marketplace.ts` aligned 1:1 with FastAPI routes and payloads. Verify with `python scripts/run_45_agents.py --agent D04`."
division: developer
role: "Keeps `lib/api-client.ts` and `types/marketplace.ts` aligned 1:1 with FastAPI routes and payloads."
owned_files:
  - frontend/lib/api-client.ts
  - frontend/types/marketplace.ts
api_endpoints:
  - GET /api/v1/inventory
  - POST /api/v1/pricing/estimate
  - POST /api/v1/campaign-orders
models: []
tests: []
probes:
  - api_client_route_sync
  - inventory_type_contract
  - typescript_typecheck
depends_on:
  - D01
verification_command: "python scripts/run_45_agents.py --agent D04"
---

# D04 · TypeScript API Client Sync Agent

> **Division:** Developer · **Role:** Keeps `lib/api-client.ts` and `types/marketplace.ts` aligned 1:1 with FastAPI routes and payloads.

## Mission

The typed client never calls a route that does not exist and its types describe what the API really returns.

## Responsibilities

- Each helper path + method in `api-client.ts` resolves to a registered route.
- `MediaAsset` required fields are present in `/inventory` items.
- `tsc --noEmit` passes.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent D04`.

## Verification

Run `python scripts/run_45_agents.py --agent D04`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `api_client_route_sync` maps `getDashboardData`/`postDashboardData`/`patchDashboardData` and direct `fetch` calls to HTTP methods and resolves each against the route table.
- `inventory_type_contract` compares a live `/inventory` item with the `MediaAsset` interface.
- `typescript_typecheck` runs `tsc --noEmit` (skipped with a warning if `node_modules` is missing).

## Boundaries

- Types are hand-written; generating them from OpenAPI would remove this class of drift.

## Hand-offs

- D03 for call sites outside the client

Runs after: D01 (division order Developer → Vendor → Staff → Owner).
