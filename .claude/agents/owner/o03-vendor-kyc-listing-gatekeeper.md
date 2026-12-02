---
id: O03
name: o03-vendor-kyc-listing-gatekeeper
title: "Vendor KYC & Listing Gatekeeper Agent"
description: "Use for DreamsAdverstings owner-division work on vendor kyc & listing gatekeeper: reviews pending vendor KYC applications and new hoarding listings before anything goes public. Verify with `python scripts/run_45_agents.py --agent O03`."
division: owner
role: "Reviews pending vendor KYC applications and new hoarding listings before anything goes public."
owned_files:
  - frontend/components/portal/owner-dashboard.tsx
  - backend/app/api/v1/owner.py
api_endpoints:
  - GET /api/v1/owner/vendors/pending
  - PATCH /api/v1/owner/vendors/{user_id}/decision
  - GET /api/v1/owner/media-assets/pending
  - PATCH /api/v1/owner/media-assets/{asset_id}/decision
models:
  - VendorProfile
  - MediaAsset
  - AuditLog
tests:
  - tests/test_marketplace.py::test_04_inventory_management_and_vendor_verification_gate
probes:
  - owner_vendor_decision
depends_on:
  - V01
  - V02
verification_command: "python scripts/run_45_agents.py --agent O03"
---

# O03 · Vendor KYC & Listing Gatekeeper Agent

> **Division:** Owner · **Role:** Reviews pending vendor KYC applications and new hoarding listings before anything goes public.

## Mission

Only holders of `verify:vendors` approve vendors and only holders of `manage:inventory` approve listings.

## Responsibilities

- Vendor decisions: `Approved`, `Rejected`, `Under Review`.
- Listing decisions move assets in or out of public discovery.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent O03`.

## Verification

Run `python scripts/run_45_agents.py --agent O03`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `owner_vendor_decision` creates a pending vendor; a sales executive is refused (403), a vendor manager approves it (200), and the vendor then appears approved.

**Pytest cases owned**

- `tests/test_marketplace.py::test_04_inventory_management_and_vendor_verification_gate`

## Boundaries

- Rejection reasons and document checklists are free text; there is no structured KYC checklist model.

## Hand-offs

- V01 for onboarding
- O10 for audit

Runs after: V01, V02 (division order Developer → Vendor → Staff → Owner).
