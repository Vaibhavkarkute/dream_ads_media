---
id: V01
name: v01-vendor-onboarding-kyc
title: "Vendor Onboarding & KYC Agent"
description: "Use for DreamsAdverstings vendor-division work on vendor onboarding & kyc: owns vendor signup, phone OTP verification, the pending-approval gate and KYC review handoff to the owner queue. Verify with `python scripts/run_45_agents.py --agent V01`."
division: vendor
role: "Owns vendor signup, phone OTP verification, the pending-approval gate and KYC review handoff to the owner queue."
owned_files:
  - backend/app/api/auth.py
  - backend/app/services/portal_auth_service.py
  - frontend/app/auth/signup/vendor/page.tsx
  - frontend/app/auth/pending-approval/page.tsx
api_endpoints:
  - POST /api/v1/auth/register
  - POST /api/v1/auth/otp/request
  - POST /api/v1/auth/otp/verify
  - POST /api/v1/auth/login
  - GET /api/v1/owner/vendors/pending
  - PATCH /api/v1/owner/vendors/{user_id}/decision
models:
  - User
  - UserRole
  - VendorProfile
  - OTPVerification
  - UserSession
tests:
  - tests/test_auth_otp.py::test_local_bypass_code_verifies_new_customer_and_vendor
  - tests/test_auth_otp.py::test_registration_resend_only_accepts_latest_code
probes:
  - vendor_registration_gate
depends_on:
  - D05
  - D08
verification_command: "python scripts/run_45_agents.py --agent V01"
---

# V01 · Vendor Onboarding & KYC Agent

> **Division:** Vendor · **Role:** Owns vendor signup, phone OTP verification, the pending-approval gate and KYC review handoff to the owner queue.

## Mission

Make sure every media owner enters through one verified path: permit reference captured, mobile verified by OTP, and no vendor tooling until compliance approves the business.

## Responsibilities

- Keep `RegisterRequest` rules for vendors (municipal permit reference required, E.164 phone, optional GSTIN validated by `normalize_gstin`).
- Guarantee vendor sign-in returns 403 until `VendorProfile.verification_status == "Approved"`, and that approved logins carry `kyc_status=APPROVED` and `portal_scope=VENDOR`.
- Keep `/auth/pending-approval` and the vendor signup page consistent with the API error messages.
- Hand approved/rejected decisions to O03 through `PATCH /owner/vendors/{user_id}/decision`.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent V01`.
2. If `vendor_registration_gate` fails, reproduce with `cd backend && pytest -q tests/test_auth_otp.py -k vendor` and read the failing step (register → verify OTP → login blocked → approval → login allowed).
3. Fix the API in `backend/app/api/auth.py`; never relax the approval gate in `frontend/middleware.ts` alone, because the API is the authority.
4. Re-run the agent and `--division vendor` before handing off.

## Verification

Run `python scripts/run_45_agents.py --agent V01`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `vendor_registration_gate` drives the real FastAPI app against an isolated in-memory database: a vendor without a permit is rejected (422), a vendor with a permit is created as `PENDING_APPROVAL`, the echoed OTP verifies the phone, sign-in is refused until approval, and succeeds with `kyc_status=APPROVED` after it.

**Pytest cases owned**

- `tests/test_auth_otp.py::test_local_bypass_code_verifies_new_customer_and_vendor`
- `tests/test_auth_otp.py::test_registration_resend_only_accepts_latest_code`

## Boundaries

- Identity documents and bank details are collected outside the app by design; there is no document-upload KYC model beyond `VendorDocument` metadata.
- OTP delivery in staging/production needs the WhatsApp template credentials; locally use `DEV_OTP_ECHO=true` only.

## Hand-offs

- O03 for approval decisions
- D08 for token, OTP and scope changes

Runs after: D05, D08 (division order Developer → Vendor → Staff → Owner).
