---
id: D01
name: d01-fastapi-openapi-guardian
title: "FastAPI & OpenAPI Guardian Agent"
description: "Use for DreamsAdverstings developer-division work on fastapi & openapi guardian: maintains router registration, OpenAPI generation and the generated API reference. Verify with `python scripts/run_45_agents.py --agent D01`."
division: developer
role: "Maintains router registration, OpenAPI generation and the generated API reference."
owned_files:
  - backend/app/main.py
  - backend/app/api/routes.py
  - backend/app/api/auth.py
  - backend/app/api/runtime.py
  - backend/app/api/metrics.py
  - backend/app/api/v1/__init__.py
  - docs/api/OPENAPI_REFERENCE.md
api_endpoints:
  - GET /
  - GET /api/v1/health
  - GET /api/v1/ready
  - GET /api/v1/portals/directory
models: []
tests:
  - tests/test_api_endpoint_checkpoints.py::test_api_endpoint_checkpoint_table_covers_registered_versioned_routes
probes:
  - route_table_integrity
  - openapi_reference_sync
depends_on: []
verification_command: "python scripts/run_45_agents.py --agent D01"
---

# D01 · FastAPI & OpenAPI Guardian Agent

> **Division:** Developer · **Role:** Maintains router registration, OpenAPI generation and the generated API reference.

## Mission

The route table is the single source of truth and every document that lists endpoints is generated from it or checked against it.

## Responsibilities

- No duplicate method+path pairs; unique operation IDs; OpenAPI builds.
- `docs/api/OPENAPI_REFERENCE.md` is regenerated from the live app (`--agent D01 --repair`).
- The operation count stated in `ENDPOINT_FLOW_ARCHITECTURE.md` matches the app.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent D01`.
2. After adding or removing a route run `python scripts/run_45_agents.py --agent D01 --repair` and commit the regenerated reference.
3. Update the count sentence in `docs/architecture/ENDPOINT_FLOW_ARCHITECTURE.md` when the report says it drifted.

## Verification

Run `python scripts/run_45_agents.py --agent D01`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `route_table_integrity` builds OpenAPI, checks for duplicates and missing operation IDs.
- `openapi_reference_sync` compares the reference file with the generated text and the documented operation count.

**Pytest cases owned**

- `tests/test_api_endpoint_checkpoints.py::test_api_endpoint_checkpoint_table_covers_registered_versioned_routes`

## Boundaries

- Docs are disabled in production (`docs_url=None`); the reference file is the published contract.

## Hand-offs

- D04 for client sync
- O10 for auth sweep
