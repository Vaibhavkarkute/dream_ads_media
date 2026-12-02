---
id: O10
name: o10-compliance-audit-supervisor
title: "Compliance & Audit Supervisor Agent"
description: "Use for DreamsAdverstings owner-division work on compliance & audit supervisor: audits authorization on every route, developer role grants, and the accuracy of the security checklist and data audit. Verify with `python scripts/run_45_agents.py --agent O10`."
division: owner
role: "Audits authorization on every route, developer role grants, and the accuracy of the security checklist and data audit."
owned_files:
  - backend/app/core/dependencies.py
  - docs/architecture/SECURITY_CHECKLIST.md
  - docs/audits/DASHBOARD_DATA_AUDIT.md
api_endpoints:
  - PUT /api/v1/developer/users/{user_id}/roles
  - GET /api/v1/developer/roles
models:
  - AuditLog
  - UserRole
tests:
  - tests/test_production_upgrade.py::test_rbac_matrix_keeps_all_roles_within_their_privilege_boundaries
  - tests/test_api_endpoint_checkpoints.py::test_api_authenticated_endpoint_checkpoints_reject_anonymous_calls
probes:
  - route_auth_sweep
  - security_checklist_parity
  - developer_role_guard
depends_on:
  - D08
verification_command: "python scripts/run_45_agents.py --agent O10"
---

# O10 · Compliance & Audit Supervisor Agent

> **Division:** Owner · **Role:** Audits authorization on every route, developer role grants, and the accuracy of the security checklist and data audit.

## Mission

No route is accidentally public, nobody can self-escalate, and the security documentation matches the code.

## Responsibilities

- Every route outside the explicit public allowlist depends on an authenticated session.
- Developers cannot grant owner/developer or change their own roles.
- `SECURITY_CHECKLIST.md` numbers (token lifetimes, PBKDF2 iterations, role list) match the code.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent O10`.
2. If `route_auth_sweep` names a new public route, either add an auth dependency or add it to `PUBLIC_ROUTES` in the orchestrator with a reason in the commit.

## Verification

Run `python scripts/run_45_agents.py --agent O10`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `route_auth_sweep` walks each route's dependency tree and fails any non-allowlisted route that is reachable without `get_current_active_user`, then calls each one anonymously expecting 401.
- `security_checklist_parity` compares the checklist with config and the role matrix.
- `developer_role_guard` has a developer try to grant `owner`, grant `developer` and change its own role (all refused) and grant `sales_executive` to someone else (allowed).

**Pytest cases owned**

- `tests/test_production_upgrade.py::test_rbac_matrix_keeps_all_roles_within_their_privilege_boundaries`
- `tests/test_api_endpoint_checkpoints.py::test_api_authenticated_endpoint_checkpoints_reject_anonymous_calls`

## Boundaries

- MFA for staff relies on WhatsApp OTP; hardware-key or TOTP MFA is not implemented.

## Hand-offs

- D08 for fixes
- D02 for control-plane changes

Runs after: D08 (division order Developer → Vendor → Staff → Owner).
