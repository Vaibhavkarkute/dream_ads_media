---
id: D09
name: d09-pytest-regression-gatekeeper
title: "Pytest Regression Gatekeeper Agent"
description: "Use for DreamsAdverstings developer-division work on pytest regression gatekeeper: runs all six backend suites and blocks on any failure or warning. Verify with `python scripts/run_45_agents.py --agent D09`."
division: developer
role: "Runs all six backend suites and blocks on any failure or warning."
owned_files:
  - backend/tests/test_auth_otp.py
  - backend/tests/test_pricing_accuracy.py
  - backend/tests/test_api_endpoint_checkpoints.py
  - backend/tests/test_dashboard_accuracy.py
  - backend/tests/test_production_upgrade.py
  - backend/tests/test_marketplace.py
  - backend/pytest.ini
api_endpoints:
  - GET /
  - GET /api/v1/health
  - GET /api/v1/ready
models: []
tests: []
probes:
  - pytest_full_suite
  - ci_runs_full_suite
depends_on: []
verification_command: "python scripts/run_45_agents.py --agent D09"
---

# D09 · Pytest Regression Gatekeeper Agent

> **Division:** Developer · **Role:** Runs all six backend suites and blocks on any failure or warning.

## Mission

The whole suite passes with zero warnings locally and in CI.

## Responsibilities

- All six files collect and pass.
- Warnings are fixed at the source or filtered by exact message and module in `pytest.ini`.
- CI runs `pytest backend/tests`, not a subset.
- The smoke routes behind checkpoints API-01–API-03 (`GET /`, `GET /api/v1/health`, `GET /api/v1/ready`) stay registered and public.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent D09` (or `cd backend && pytest -q`).

## Verification

Run `python scripts/run_45_agents.py --agent D09`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `pytest_full_suite` runs the suite once per orchestrator run and shares the JUnit results with every agent's `tests` list.
- `ci_runs_full_suite` checks `.github/workflows/ci-cd.yml` runs the full test directory with a pinned ruff.

## Boundaries

- `test_concurrent_invoice_allocation_and_double_booking_on_postgres` runs only when `TEST_DATABASE_URL` points at PostgreSQL (it is skipped on SQLite); give CI a PostgreSQL service so it runs on every push.

## Hand-offs

- All agents consume its results
