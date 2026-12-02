---
id: D06
name: d06-db-backup-repo-hygiene
title: "DB Backup & Repo Hygiene Agent"
description: "Use for DreamsAdverstings developer-division work on db backup & repo hygiene: runs backup/cleanup scripts safely, cleans stale booking holds and orphaned records, and keeps build artifacts, caches and local databases out of the repository. Verify with `python scripts/run_45_agents.py --agent D06`."
division: developer
role: "Runs backup/cleanup scripts safely, cleans stale booking holds and orphaned records, and keeps build artifacts, caches and local databases out of the repository."
owned_files:
  - scripts/backup_db.sh
  - scripts/cleanup_repository.sh
  - backend/app/seed_data.json
  - .gitignore
api_endpoints:
  - POST /api/v1/automation/run-cycle
  - GET /api/v1/ready
models:
  - Booking
  - BookingStatusHistory
  - UserSession
  - RefreshToken
  - OTPVerification
tests: []
probes:
  - repo_hygiene
  - shell_syntax
  - seed_data_integrity
  - hold_expiry_reaper
  - worker_db_jobs
  - orphan_guard
depends_on:
  - D05
  - D07
verification_command: "python scripts/run_45_agents.py --agent D06"
---

# D06 · DB Backup & Repo Hygiene Agent

> **Division:** Developer · **Role:** Runs backup/cleanup scripts safely, cleans stale booking holds and orphaned records, and keeps build artifacts, caches and local databases out of the repository.

## Mission

The repository contains source, not artifacts or secrets; operational scripts are syntactically sound; the database never accumulates stale payment holds, expired auth artifacts or orphaned rows.

## Responsibilities

- No `__pycache__`, `.pyc`, local `.db`, `tsbuildinfo`, Playwright results or `.env` tracked by git.
- No `__pycache__` on disk inside the project (`--repair` removes them).
- Backup and cleanup scripts pass `bash -n`.
- Stale `Payment Pending` holds past `hold_expires_at` are cancelled with a `booking_status_history` row; live holds are untouched (`worker.release_expired_booking_holds`, also run by `POST /api/v1/automation/run-cycle` and the worker cycle).
- Expired sessions, refresh tokens and OTP challenges are revoked/consumed (`worker.expire_auth_artifacts`).
- No orphans: every integer `*_id` column is foreign-key backed, the database rejects a dangling reference, and `PRAGMA foreign_key_check` is clean after seeding and the cleanup cycle.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent D06`; use `--repair` to delete `__pycache__` directories.
2. To untrack an artifact: `git rm --cached <path>` and add a `.gitignore` rule.
3. If `hold_expiry_reaper` or `worker_db_jobs` fails, fix `backend/app/workers/worker.py` with D07; if `orphan_guard` fails, add the missing `ForeignKey` in `models/entities.py` and a migration with D05.
4. Take a backup with `scripts/backup_db.sh` before any manual cleanup on a real database; never hand-delete rows in production.

## Verification

Run `python scripts/run_45_agents.py --agent D06`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `repo_hygiene` inspects `git ls-files` and the working tree.
- `shell_syntax` runs `bash -n` on the owned scripts.
- `seed_data_integrity` checks the seed JSON for unique IDs and required fields.
- `hold_expiry_reaper` seeds an expired and a live `Payment Pending` hold in a sandbox database and runs the real worker: only the expired hold is cancelled, with history.
- `worker_db_jobs` expires a stale session and OTP challenge and leaves the live session alone.
- `orphan_guard` checks foreign-key coverage of every `*_id` column, proves a dangling `user_roles` insert is rejected with foreign keys enforced, then runs `PRAGMA foreign_key_check` after seed + cleanup.

## Boundaries

- Backups are only as good as restore tests; schedule a restore rehearsal in staging.

## Hand-offs

- D05 for schema and new foreign keys
- D07 for worker scheduling and retries
- D12 for deployment

Runs after: D05, D07 (division order Developer → Vendor → Staff → Owner).
