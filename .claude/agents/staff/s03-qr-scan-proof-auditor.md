---
id: S03
name: s03-qr-scan-proof-auditor
title: "QR Scan & Proof Auditor Agent"
description: "Use for DreamsAdverstings staff-division work on qr scan & proof auditor: audits `/scan/[code]` QR scans, the scan-to-book flow and proof-of-play uploads. Verify with `python scripts/run_45_agents.py --agent S03`."
division: staff
role: "Audits `/scan/[code]` QR scans, the scan-to-book flow and proof-of-play uploads."
owned_files:
  - frontend/app/scan/[code]/page.tsx
  - frontend/components/marketplace/scan-to-book.tsx
  - backend/app/services/qr_and_review_service.py
  - frontend/components/portal/operations-review.tsx
api_endpoints:
  - GET /api/v1/qr/{qr_token_or_asset_id}
  - POST /api/v1/uploads/presign
  - GET /api/v1/owner/proofs
  - PATCH /api/v1/owner/proofs/{proof_id}/decision
models:
  - ProofOfDisplay
  - CampaignExecution
tests:
  - tests/test_production_upgrade.py::test_qr_resolution_rejects_bad_signatures_and_expired_compliance
  - tests/test_api_endpoint_checkpoints.py::test_qr_scan_returns_the_placement_fields_the_scan_page_renders
  - tests/test_production_upgrade.py::test_proof_of_display_review_queue
probes:
  - qr_scan_contract
depends_on:
  - V02
verification_command: "python scripts/run_45_agents.py --agent S03"
---

# S03 · QR Scan & Proof Auditor Agent

> **Division:** Staff · **Role:** Audits `/scan/[code]` QR scans, the scan-to-book flow and proof-of-play uploads.

## Mission

A scanned QR code always resolves to the right placement with the fields the scan page renders, and unknown codes fail cleanly.

## Responsibilities

- Keep `GET /qr/{code}` returning every field of the `ScanResult` type in `scan-to-book.tsx`.
- Reject tampered QR signatures and placements with expired permits.
- Proof uploads use `purpose=proof_of_display` presigned URLs.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent S03`.

## Verification

Run `python scripts/run_45_agents.py --agent S03`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `qr_scan_contract` resolves a real seed asset over HTTP and compares the payload with the `ScanResult` type parsed from `scan-to-book.tsx`; an unknown code must return 404.

**Pytest cases owned**

- `tests/test_production_upgrade.py::test_qr_resolution_rejects_bad_signatures_and_expired_compliance`
- `tests/test_api_endpoint_checkpoints.py::test_qr_scan_returns_the_placement_fields_the_scan_page_renders`

## Boundaries

- Viewing proof photos needs private S3 storage; GPS is optional and not yet cross-checked against the placement coordinates.

## Hand-offs

- O05 for payout release after proof
- S02 for field proof

Runs after: V02 (division order Developer → Vendor → Staff → Owner).
