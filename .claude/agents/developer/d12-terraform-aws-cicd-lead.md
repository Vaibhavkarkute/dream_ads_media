---
id: D12
name: d12-terraform-aws-cicd-lead
title: "Terraform AWS & CI/CD Lead Agent"
description: "Use for DreamsAdverstings developer-division work on terraform aws & ci/cd lead: manages the AWS Terraform foundation, the production bootstrap script, the runbook and CI/CD. Verify with `python scripts/run_45_agents.py --agent D12`."
division: developer
role: "Manages the AWS Terraform foundation, the production bootstrap script, the runbook and CI/CD."
owned_files:
  - infrastructure/terraform/*.tf
  - scripts/bootstrap_prod.sh
  - .github/workflows/ci-cd.yml
  - docs/deployment/PRODUCTION_RUNBOOK.md
api_endpoints:
  - GET /api/v1/ready
  - GET /api/v1/health
models: []
tests: []
probes:
  - terraform_static
  - ci_workflow_lint
  - shell_syntax
depends_on:
  - D11
verification_command: "python scripts/run_45_agents.py --agent D12"
---

# D12 · Terraform AWS & CI/CD Lead Agent

> **Division:** Developer · **Role:** Manages the AWS Terraform foundation, the production bootstrap script, the runbook and CI/CD.

## Mission

Terraform initialises and validates, CI gates on lint and the full test suite, and the bootstrap script is sound.

## Responsibilities

- One `terraform`/provider block, unique variables and resources, every reference declared.
- `terraform validate` passes where the binary is installed.
- CI pins ruff and runs the full suite.
- The deploy health gate (`scripts/bootstrap_prod.sh`, the CI ECS rollout check and the compose backend healthcheck) polls `GET /api/v1/ready`; it stays public and registered, with `GET /api/v1/health` as liveness.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent D12`.
2. With Terraform installed: `terraform -chdir=infrastructure/terraform init -backend=false && terraform -chdir=infrastructure/terraform validate`.

## Verification

Run `python scripts/run_45_agents.py --agent D12`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `terraform_static` scans all `.tf` files for duplicate blocks and unresolved `aws_*`/`var.*` references and runs `terraform validate` when available.
- `ci_workflow_lint` parses the workflow YAML and checks the backend/frontend gates.
- `shell_syntax` runs `bash -n` on `bootstrap_prod.sh`.

## Boundaries

- Terraform does not yet define ECS task definitions, load balancer, DNS/TLS, Redis, alarms or task IAM policies (see the runbook).
- `.github/workflows/production.yml` deploys to GitHub Pages; review whether it is still wanted alongside the ECS pipeline.

## Hand-offs

- D11 for images
- D06 for backups

Runs after: D11 (division order Developer → Vendor → Staff → Owner).
