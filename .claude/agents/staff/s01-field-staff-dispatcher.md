---
id: S01
name: s01-field-staff-dispatcher
title: "Field Staff Dispatcher Agent"
description: "Use for DreamsAdverstings staff-division work on field staff dispatcher: assigns mounting and inspection work by permission and keeps the staff workspace queues truthful. Verify with `python scripts/run_45_agents.py --agent S01`."
division: staff
role: "Assigns mounting and inspection work by permission and keeps the staff workspace queues truthful."
owned_files:
  - backend/app/api/v1/staff.py
  - backend/app/services/staff_service.py
  - frontend/components/portal/staff-dashboard.tsx
  - frontend/data/legacy-demo-staff.ts
api_endpoints:
  - GET /api/v1/staff/workspace
models:
  - User
  - Role
  - UserRole
tests:
  - tests/test_production_upgrade.py::test_prod_02_11_role_staff_permissions
probes:
  - staff_workspace_permissions
depends_on:
  - D08
verification_command: "python scripts/run_45_agents.py --agent S01"
---

# S01 · Field Staff Dispatcher Agent

> **Division:** Staff · **Role:** Assigns mounting and inspection work by permission and keeps the staff workspace queues truthful.

## Mission

Each staff member sees exactly the queues their role permits, with real counts.

## Responsibilities

- Queue visibility in `/staff/workspace` derives from server-owned permissions.
- Work assignment (`StaffManagementService.assign_work`) requires `manage:campaigns` or owner.
- `legacy-demo-staff.ts` stays display-only and labelled as legacy examples.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent S01`.

## Verification

Run `python scripts/run_45_agents.py --agent S01`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `staff_workspace_permissions` signs in an installation-staff member and a sales manager in an isolated database and requires each workspace to expose only queues backed by that role's permissions; customers get 403.

**Pytest cases owned**

- `tests/test_production_upgrade.py::test_prod_02_11_role_staff_permissions`

## Boundaries

- There is no persisted per-person task assignment or zone model; queues are shared counts. Assignments in `StaffManagementService` are process-local.

## Hand-offs

- S02 for installation work
- O01 for staff sales attribution

Runs after: D08 (division order Developer → Vendor → Staff → Owner).
