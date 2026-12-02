---
id: O08
name: o08-city-expansion-map-strategist
title: "City Expansion & Map Strategist Agent"
description: "Use for DreamsAdverstings owner-division work on city expansion & map strategist: analyses inventory coverage across Pune areas and expansion cities from map and inventory data. Verify with `python scripts/run_45_agents.py --agent O08`."
division: owner
role: "Analyses inventory coverage across Pune areas and expansion cities from map and inventory data."
owned_files:
  - backend/app/services/ai_planner.py
  - frontend/components/marketplace/public-media-map.tsx
  - frontend/components/marketplace/inventory-browser.tsx
api_endpoints:
  - GET /api/v1/map/pins
  - GET /api/v1/inventory
  - GET /api/v1/map/status
models:
  - City
  - Area
  - MediaAsset
tests: []
probes:
  - inventory_geo_coverage
depends_on:
  - V02
verification_command: "python scripts/run_45_agents.py --agent O08"
---

# O08 · City Expansion & Map Strategist Agent

> **Division:** Owner · **Role:** Analyses inventory coverage across Pune areas and expansion cities from map and inventory data.

## Mission

Coverage numbers are accurate and every pin sits where it claims to be.

## Responsibilities

- Seed coordinates fall inside the Pune metropolitan bounding box.
- Map pins and inventory totals agree.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent O08`.

## Verification

Run `python scripts/run_45_agents.py --agent O08`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `inventory_geo_coverage` checks coordinates are inside the Pune box, reports area/format coverage, and requires `/map/pins` to cover the public inventory.

## Boundaries

- There is no search-demand dataset; expansion analysis covers supply only until search analytics are stored.

## Hand-offs

- S09 for planning

Runs after: V02 (division order Developer → Vendor → Staff → Owner).
