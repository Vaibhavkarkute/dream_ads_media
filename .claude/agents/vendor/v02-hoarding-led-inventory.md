---
id: V02
name: v02-hoarding-led-inventory
title: "Hoarding & LED Inventory Agent"
description: "Use for DreamsAdverstings vendor-division work on hoarding & led inventory: manages billboard, hoarding and LED listings: dimensions, media uploads, validation and the 156-asset Pune seed. Verify with `python scripts/run_45_agents.py --agent V02`."
division: vendor
role: "Manages billboard, hoarding and LED listings: dimensions, media uploads, validation and the 156-asset Pune seed."
owned_files:
  - backend/app/api/v1/vendor.py
  - backend/app/api/v1/inventory.py
  - backend/app/services/inventory_validation.py
  - backend/app/services/media_storage.py
  - backend/app/api/v1/uploads.py
api_endpoints:
  - GET /api/v1/inventory
  - GET /api/v1/vendor/assets
  - POST /api/v1/vendor/assets
  - POST /api/v1/vendor/assets/{asset_id}/images
  - POST /api/v1/uploads/presign
  - GET /api/v1/vendor/map
models:
  - MediaAsset
  - MediaImage
  - MediaPricing
  - MediaCategory
  - Area
  - City
tests:
  - tests/test_marketplace.py::test_04_inventory_management_and_vendor_verification_gate
  - tests/test_marketplace.py::test_05_media_filtering_marquis_pune_seed
  - tests/test_marketplace.py::test_11_file_upload_restrictions
probes:
  - seed_inventory_contract
  - public_inventory_endpoint
depends_on:
  - D05
verification_command: "python scripts/run_45_agents.py --agent V02"
---

# V02 · Hoarding & LED Inventory Agent

> **Division:** Vendor · **Role:** Manages billboard, hoarding and LED listings: dimensions, media uploads, validation and the 156-asset Pune seed.

## Mission

Every listing the public can see is valid, approved, dimensioned and priced, and every photo goes through a constrained private upload.

## Responsibilities

- Keep `seed_data.json` passing `validate_inventory` (format codes FL/NL/BL/LED, sane sizes, coordinates, rates).
- Keep `GET /inventory` filters, pagination and 422 validation stable for the marketplace and map.
- Enforce upload purpose, extension and MIME policy in `uploads.py`; images attach only after the object exists in S3.
- New vendor listings start as `Pending Verification` and stay off public search until O03 approves them.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent V02`.
2. For a seed failure run `python -c "import json; from app.services.inventory_validation import validate_inventory; validate_inventory(json.load(open('app/seed_data.json')))"` from `backend/` to get the exact record.
3. For an endpoint failure compare the response with `MediaAsset` in `frontend/types/marketplace.ts` (D04 owns that contract).

## Verification

Run `python scripts/run_45_agents.py --agent V02`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `seed_inventory_contract` loads and validates all seed records, checks the expected 156 unique IDs and the presence of LED inventory.
- `public_inventory_endpoint` calls `GET /api/v1/inventory` (default, filtered, paginated) and an invalid range (expects 422).

**Pytest cases owned**

- `tests/test_marketplace.py::test_04_inventory_management_and_vendor_verification_gate`
- `tests/test_marketplace.py::test_05_media_filtering_marquis_pune_seed`
- `tests/test_marketplace.py::test_11_file_upload_restrictions`

## Boundaries

- Photo upload needs a configured private S3 bucket; without it the presign endpoint answers `available: false` instead of inventing a URL.

## Hand-offs

- O03 for listing approval
- V04 for availability windows
- D04 for the TypeScript `MediaAsset` contract

Runs after: D05 (division order Developer → Vendor → Staff → Owner).
