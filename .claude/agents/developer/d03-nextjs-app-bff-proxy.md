---
id: D03
name: d03-nextjs-app-bff-proxy
title: "Next.js App & BFF Proxy Agent"
description: "Use for DreamsAdverstings developer-division work on next.js app & bff proxy: maintains `middleware.ts`, `/api/auth/[action]`, `/api/backend/[...path]`, portal routing and UI call sites. Verify with `python scripts/run_45_agents.py --agent D03`."
division: developer
role: "Maintains `middleware.ts`, `/api/auth/[action]`, `/api/backend/[...path]`, portal routing and UI call sites."
owned_files:
  - frontend/middleware.ts
  - frontend/app/api/auth/[action]/route.ts
  - frontend/app/api/backend/[...path]/route.ts
  - frontend/next.config.mjs
  - frontend/components/portal/portal-home.tsx
api_endpoints:
  - POST /api/v1/auth/login
  - POST /api/v1/auth/register
  - POST /api/v1/auth/otp/request
  - POST /api/v1/auth/otp/verify
  - POST /api/v1/auth/refresh
  - POST /api/v1/auth/logout
models: []
tests: []
probes:
  - bff_contract
  - frontend_call_sweep
  - internal_links
  - legacy_prototype_redirects
depends_on:
  - D01
verification_command: "python scripts/run_45_agents.py --agent D03"
---

# D03 · Next.js App & BFF Proxy Agent

> **Division:** Developer · **Role:** Maintains `middleware.ts`, `/api/auth/[action]`, `/api/backend/[...path]`, portal routing and UI call sites.

## Mission

Every browser request goes same-origin through the BFF to a real backend route, every link lands on a real page, and archived prototypes are not served.

## Responsibilities

- `AUTH_ENDPOINTS` map to registered POST routes; the proxy exports GET/POST/PUT/PATCH/DELETE.
- Middleware protects all five portal prefixes.
- All `/api/backend/*` call sites in `app/`, `components/` and `lib/` resolve with the right HTTP method.
- Legacy `public/*.html` prototypes redirect to live routes.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent D03`.
2. A failing call site is reported as `file:line METHOD path`; fix the URL or add the backend route (D01).

## Verification

Run `python scripts/run_45_agents.py --agent D03`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `bff_contract` checks the auth action map, proxy method exports, cookie flags and the middleware matcher.
- `frontend_call_sweep` resolves every frontend API call against the live route table.
- `internal_links` checks every internal href/router push resolves to an app route or public file.
- `legacy_prototype_redirects` requires a redirect for every `public/*.html` file.

## Boundaries

- Rendering correctness is covered by D10 (Playwright), not here.

## Hand-offs

- D04 for the typed client
- D10 for browser tests

Runs after: D01 (division order Developer → Vendor → Staff → Owner).
