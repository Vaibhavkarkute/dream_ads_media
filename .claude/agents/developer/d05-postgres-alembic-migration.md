---
id: D05
name: d05-postgres-alembic-migration
title: "PostgreSQL & Alembic Migration Agent"
description: "Use for DreamsAdverstings developer-division work on postgresql & alembic migration: manages `entities.py`, migrations 001–009, the CLI and idempotent seeding. Verify with `python scripts/run_45_agents.py --agent D05`."
division: developer
role: "Manages `entities.py`, migrations 001–009, the CLI and idempotent seeding."
owned_files:
  - backend/app/db.py
  - backend/app/models/entities.py
  - backend/migrations/env.py
  - backend/migrations/versions/*.py
  - backend/app/seed.py
  - backend/app/cli.py
api_endpoints:
  - GET /api/v1/ready
models:
  - User
  - Role
  - Permission
  - RolePermission
tests:
  - tests/test_production_upgrade.py::test_document_numbers_are_sequential_per_financial_year
probes:
  - migration_chain
  - migration_model_parity
  - seed_idempotency
depends_on:
  - D01
verification_command: "python scripts/run_45_agents.py --agent D05"
---

# D05 · PostgreSQL & Alembic Migration Agent

> **Division:** Developer · **Role:** Manages `entities.py`, migrations 001–009, the CLI and idempotent seeding.

## Mission

A clean database upgraded to head matches the SQLAlchemy models exactly, and seeding twice changes nothing.

## Responsibilities

- Single linear revision chain `001_initial_schema → 009_enquiry_staff_attribution`.
- `alembic upgrade head` then autogenerate comparison shows no differences.
- `run_seed` is idempotent.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent D05`.
2. For model changes: add a new revision (never edit an applied one), keep it backward compatible (expand → migrate → contract), and re-run this agent.

## Verification

Run `python scripts/run_45_agents.py --agent D05`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `migration_chain` parses revisions and requires one base, one head and no branches.
- `migration_model_parity` upgrades a scratch SQLite database in `.agent-runtime/` to head and runs Alembic's metadata comparison.
- `seed_idempotency` runs the RBAC seed twice against an isolated database and compares row counts.

## Boundaries

- Parity runs on SQLite in every orchestrator pass. Revision `010` was also verified on PostgreSQL 16 (fresh `upgrade head` and upgrade from 009 with data, then downgrade and re-upgrade); re-run `alembic upgrade head && alembic check` against staging before each release.

## Hand-offs

- D06 for backups

Runs after: D01 (division order Developer → Vendor → Staff → Owner).
