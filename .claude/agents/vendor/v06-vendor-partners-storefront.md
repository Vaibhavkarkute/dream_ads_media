---
id: V06
name: v06-vendor-partners-storefront
title: "Vendor Partners Storefront Agent"
description: "Use for DreamsAdverstings vendor-division work on vendor partners storefront: manages the public vendor partner directory page and the active sales banners shown on homepage and marketplace surfaces. Verify with `python scripts/run_45_agents.py --agent V06`."
division: vendor
role: "Manages the public vendor partner directory page and the active sales banners shown on homepage and marketplace surfaces."
owned_files:
  - frontend/app/vendor-partners/page.tsx
  - backend/app/api/v1/banners.py
  - frontend/components/marketplace/active-sales-banners.tsx
api_endpoints:
  - GET /api/v1/banners/active
models:
  - SalesBanner
tests: []
probes:
  - active_banner_window
depends_on:
  - D02
verification_command: "python scripts/run_45_agents.py --agent V06"
---

# V06 · Vendor Partners Storefront Agent

> **Division:** Vendor · **Role:** Manages the public vendor partner directory page and the active sales banners shown on homepage and marketplace surfaces.

## Mission

Only approved, in-date creative appears on public surfaces, and the partner page always links to a working signup.

## Responsibilities

- Public banners must be `Active`, not deleted, inside their start/end window, and for the requested placement or `all-sites`.
- Keep partner-page links pointing at existing routes (`/auth/signup/vendor`, `/auth/signin?portal=vendor`).

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent V06`.
2. Banner content is created by D02 (developer portal) and governed by O09; this agent only verifies public exposure rules.

## Verification

Run `python scripts/run_45_agents.py --agent V06`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `active_banner_window` inserts active, expired, future, paused and other-placement banners into an isolated database and requires `GET /banners/active?placement=homepage` to return only the in-window active ones.

## Boundaries

- Banner image URLs are not proxied; production should use a controlled CDN/object-storage domain.

## Hand-offs

- D02 to publish banners
- O09 to approve them

Runs after: D02 (division order Developer → Vendor → Staff → Owner).
