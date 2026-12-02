---
id: D11
name: d11-docker-nginx-standalone-lead
title: "Docker, Nginx & Standalone Lead Agent"
description: "Use for DreamsAdverstings developer-division work on docker, nginx & standalone lead: manages compose files, Dockerfiles, `nginx.conf` and the Next.js standalone asset copy. Verify with `python scripts/run_45_agents.py --agent D11`."
division: developer
role: "Manages compose files, Dockerfiles, `nginx.conf` and the Next.js standalone asset copy."
owned_files:
  - docker-compose.yml
  - docker-compose.prod.yml
  - infrastructure/docker/Dockerfile.backend
  - infrastructure/docker/Dockerfile.frontend
  - infrastructure/docker/nginx.conf
  - frontend/scripts/copy-standalone-assets.mjs
api_endpoints:
  - GET /api/v1/health
  - GET /api/v1/ready
models: []
tests: []
probes:
  - compose_nginx_consistency
  - dockerfile_hardening
  - standalone_script_syntax
depends_on:
  - D07
verification_command: "python scripts/run_45_agents.py --agent D11"
---

# D11 · Docker, Nginx & Standalone Lead Agent

> **Division:** Developer · **Role:** Manages compose files, Dockerfiles, `nginx.conf` and the Next.js standalone asset copy.

## Mission

`docker compose up --build` wires the right images, ports, health checks and entrypoints, and Nginx points at them.

## Responsibilities

- Compose services: postgres, redis, migrate, backend, worker, frontend (+ nginx in prod).
- Backend command `uvicorn app.api.routes:app` imports; Nginx upstreams match service names and ports.
- Images run as non-root with health checks.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent D11`.
2. With Docker available also run `docker compose config -q` and `docker compose -f docker-compose.prod.yml config -q`.

## Verification

Run `python scripts/run_45_agents.py --agent D11`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `compose_nginx_consistency` parses both compose files and `nginx.conf`.
- `dockerfile_hardening` checks `USER` and `HEALTHCHECK`.
- `standalone_script_syntax` runs `node --check` on the asset-copy script.

## Boundaries

- Base images are tag-pinned, not digest-pinned (production audit P1).

## Hand-offs

- D12 for cloud deployment

Runs after: D07 (division order Developer → Vendor → Staff → Owner).
