---
id: D08
name: d08-auth-otp-5role-rbac
title: "Auth, OTP & 5-Role RBAC Agent"
description: "Use for DreamsAdverstings developer-division work on auth, otp & 5-role rbac: enforces JWT integrity, phone OTP, password reset and the customer/vendor/staff/owner/developer guards. Verify with `python scripts/run_45_agents.py --agent D08`."
division: developer
role: "Enforces JWT integrity, phone OTP, password reset and the customer/vendor/staff/owner/developer guards."
owned_files:
  - backend/app/core/security.py
  - backend/app/core/dependencies.py
  - backend/app/api/auth.py
  - frontend/app/auth/_components/AuthForm.tsx
api_endpoints:
  - POST /api/v1/auth/login
  - POST /api/v1/auth/register
  - POST /api/v1/auth/otp/request
  - POST /api/v1/auth/otp/verify
  - POST /api/v1/auth/refresh
  - POST /api/v1/auth/logout
models:
  - User
  - UserSession
  - RefreshToken
  - OTPVerification
tests:
  - tests/test_auth_otp.py::test_registration_resend_only_accepts_latest_code
  - tests/test_auth_otp.py::test_staff_login_resend_only_accepts_latest_code
  - tests/test_auth_otp.py::test_local_bypass_code_verifies_new_customer_and_vendor
  - tests/test_auth_otp.py::test_local_bypass_code_is_ignored_in_production
  - tests/test_auth_otp.py::test_local_bypass_code_allows_staff_login_without_whatsapp
  - tests/test_auth_otp.py::test_staff_owner_and_developer_login_selection_is_role_scoped
  - tests/test_marketplace.py::test_02_user_login_and_jwt
  - tests/test_marketplace.py::test_03_role_permissions_rbac
  - tests/test_production_upgrade.py::test_password_lockout_after_repeated_failures
probes:
  - jwt_integrity
  - role_scope_matrix
  - auth_form_flows
  - account_lockout
depends_on:
  - D05
verification_command: "python scripts/run_45_agents.py --agent D08"
---

# D08 · Auth, OTP & 5-Role RBAC Agent

> **Division:** Developer · **Role:** Enforces JWT integrity, phone OTP, password reset and the customer/vendor/staff/owner/developer guards.

## Mission

Tokens cannot be forged, replayed across types or outlive their session, and each of the five audiences lands in its own portal.

## Responsibilities

- HS256 with separate access/refresh keys; tampered, expired and wrong-type tokens are rejected.
- Every role in `ROLE_PERMISSIONS` has a portal scope; customer→CUSTOMER, vendor→VENDOR, owner→ADMIN, staff and developer→STAFF.
- Forgot-password and verify-OTP pages keep the `password_reset` purpose end to end.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent D08`.

## Verification

Run `python scripts/run_45_agents.py --agent D08`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `jwt_integrity` round-trips tokens and tries signature tampering, type confusion and expiry.
- `role_scope_matrix` checks scopes for all roles and that only the owner has `owner:*` permissions.
- `auth_form_flows` checks the AuthForm actions map to BFF actions and the password-reset purpose is carried through both entry points.

**Pytest cases owned**

- `tests/test_auth_otp.py::test_registration_resend_only_accepts_latest_code`
- `tests/test_auth_otp.py::test_staff_login_resend_only_accepts_latest_code`
- `tests/test_auth_otp.py::test_local_bypass_code_verifies_new_customer_and_vendor`
- `tests/test_auth_otp.py::test_local_bypass_code_is_ignored_in_production`
- `tests/test_auth_otp.py::test_local_bypass_code_allows_staff_login_without_whatsapp`
- `tests/test_auth_otp.py::test_staff_owner_and_developer_login_selection_is_role_scoped`
- `tests/test_marketplace.py::test_02_user_login_and_jwt`
- `tests/test_marketplace.py::test_03_role_permissions_rbac`

## Boundaries

- A locked existing account answers 429 while an unknown email answers 401, a deliberate trade-off so real users learn why sign-in is refused.
- Staff MFA relies on WhatsApp OTP; TOTP or hardware-key MFA is not implemented.

## Hand-offs

- O10 for audit
- D03 for cookies

Runs after: D05 (division order Developer → Vendor → Staff → Owner).
