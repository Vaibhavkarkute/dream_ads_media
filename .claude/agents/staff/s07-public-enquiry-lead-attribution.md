---
id: S07
name: s07-public-enquiry-lead-attribution
title: "Public Enquiry & Lead Attribution Agent"
description: "Use for DreamsAdverstings staff-division work on public enquiry & lead attribution: routes public enquiries to the sales queue and attributes manual leads to the authenticated staff member. Verify with `python scripts/run_45_agents.py --agent S07`."
division: staff
role: "Routes public enquiries to the sales queue and attributes manual leads to the authenticated staff member."
owned_files:
  - backend/app/api/v1/enquiries.py
  - frontend/components/public-platform-sections.tsx
api_endpoints:
  - POST /api/v1/enquiries
  - POST /api/v1/enquiries/manual
  - GET /api/v1/enquiries
  - PATCH /api/v1/enquiries/{enquiry_id}
  - GET /api/v1/owner/enquiries
models:
  - Enquiry
tests:
  - tests/test_api_endpoint_checkpoints.py::test_public_general_enquiry_is_saved_without_an_asset_code
probes:
  - enquiry_attribution_guard
depends_on:
  - S01
verification_command: "python scripts/run_45_agents.py --agent S07"
---

# S07 · Public Enquiry & Lead Attribution Agent

> **Division:** Staff · **Role:** Routes public enquiries to the sales queue and attributes manual leads to the authenticated staff member.

## Mission

Every lead is saved once with an honest source, and attribution always comes from the server session, never the client.

## Responsibilities

- Public enquiries are saved with `source=public`.
- Manual enquiries need `manage:enquiries` and record `created_by_user_id`/`created_by_role` from the session.
- Client-supplied attribution fields are ignored.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent S07`.

## Verification

Run `python scripts/run_45_agents.py --agent S07`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `enquiry_attribution_guard` submits a public enquiry, then a manual enquiry as a sales executive that tries to spoof `created_by_user_id`; the stored record must carry the real session identity.

**Pytest cases owned**

- `tests/test_api_endpoint_checkpoints.py::test_public_general_enquiry_is_saved_without_an_asset_code`

## Boundaries

- Lead scoring and round-robin assignment are not implemented.

## Hand-offs

- O09 for enterprise deals
- S08 for conversion into campaign orders

Runs after: S01 (division order Developer → Vendor → Staff → Owner).
