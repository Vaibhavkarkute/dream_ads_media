---
id: D10
name: d10-playwright-e2e-origin-verifier
title: "Playwright E2E & Origin Verifier Agent"
description: "Use for DreamsAdverstings developer-division work on playwright e2e & origin verifier: maintains and executes `portals.spec.ts`, `marketplace.spec.ts` and `auth-origin.spec.ts`. Verify with `python scripts/run_45_agents.py --agent D10`."
division: developer
role: "Maintains and executes `portals.spec.ts`, `marketplace.spec.ts` and `auth-origin.spec.ts`."
owned_files:
  - frontend/playwright.config.ts
  - frontend/e2e/portals.spec.ts
  - frontend/e2e/marketplace.spec.ts
  - frontend/e2e/auth-origin.spec.ts
api_endpoints:
  - POST /api/v1/auth/register
  - POST /api/v1/auth/login
  - POST /api/v1/auth/logout
  - GET /api/v1/inventory
  - GET /api/v1/qr/{qr_token_or_asset_id}
models: []
tests: []
probes:
  - playwright_inventory
depends_on:
  - D03
verification_command: "python scripts/run_45_agents.py --agent D10"
---

# D10 · Playwright E2E & Origin Verifier Agent

> **Division:** Developer · **Role:** Maintains and executes `portals.spec.ts`, `marketplace.spec.ts` and `auth-origin.spec.ts`.

## Mission

Browser specs load, target real routes, and run wherever Chromium can launch.

## Responsibilities

- `playwright test --list` enumerates tests in all three specs.
- Every `page.goto` path resolves to an app route.
- With `--e2e`, all 13 tests in `auth-origin.spec.ts`, `marketplace.spec.ts` and `portals.spec.ts` pass in a real browser against a production build and the live FastAPI backend.
- The FastAPI routes the specs reach through the BFF stay registered: `/api/auth/signup` → `POST /api/v1/auth/register`, `/api/auth/signin` → `POST /api/v1/auth/login`, logout, `/api/backend/inventory` and `/api/backend/qr/{code}`.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent D10 --e2e` (needs `cd frontend && npm ci` once).
2. The orchestrator handles the rest: it reuses a backend already answering `BACKEND_INTERNAL_URL/ready` (default `http://127.0.0.1:8013/api/v1`) or migrates and RBAC-seeds a scratch SQLite database in `.agent-runtime/` and starts uvicorn there; it uses Playwright's bundled Chromium if it launches, otherwise a local Google Chrome/Chromium, or `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH`; Playwright's `webServer` builds and serves the standalone frontend on :3101. The backend and scratch files are removed afterwards.
3. If no browser can launch, install one with `cd frontend && npx playwright install chromium`.
4. Stop any old server on :3101 first: Playwright reuses an existing server locally, and a stale one serves an outdated build.

## Verification

Run `python scripts/run_45_agents.py --agent D10`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `playwright_inventory` lists all tests without launching a browser, checks every `page.goto` target is an app route and every mocked `/api/backend/*` path is a live endpoint; with `--e2e` it runs the full browser suite (`playwright test`) against the production build and a live backend, after a one-second launch probe picks a browser that actually starts on this host.

## Boundaries

- Browser execution runs only with `--e2e`; without it the report records the browser run as not executed, never as passed.
- The marketplace and portal specs mock `/api/backend/*` responses; the auth-origin specs are the ones that reach the real backend.

## Hand-offs

- D03 for routes

Runs after: D03 (division order Developer → Vendor → Staff → Owner).
