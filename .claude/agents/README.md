# DreamsAdverstings agent workforce (45 agents)

Each file defines one verification agent with YAML frontmatter (`id`, `name`, `title`, `description`, `division`,
`role`, `owned_files`, `api_endpoints`, `models`, `tests`, `probes`, `depends_on`, `verification_command`) followed by
its operating instructions. `scripts/run_45_agents.py` reads these files; the frontmatter is the contract it verifies.
`name` + `description` also make every file a valid Claude Code subagent.

## Location

The definitions live in `.claude/agents/<division>/`, which makes each file a Claude Code project subagent as well as an
orchestrator contract. `scripts/run_45_agents.py` reads `.claude/agents/` (and only falls back to a root-level `agents/`
folder if `.claude/agents/` is missing).

| Division | Folder | Agents | Covers |
|---|---|---|---|
| Developer | `developer/` | D01–D12 | FastAPI/OpenAPI, control plane, Next.js BFF, API client, Alembic, hygiene, worker, auth/RBAC, pytest, Playwright, Docker/Nginx, Terraform/CI |
| Vendor | `vendor/` | V01–V11 | Onboarding/KYC, inventory, pricing, availability, bookings, storefront, GST split, payouts, analytics, alerts, reviews |
| Staff | `staff/` | S01–S11 | Dispatch, mounting, QR/proof, LED uptime, maintenance, takedown, enquiries, concierge, planning, checkout, moderation |
| Owner | `owner/` | O01–O11 | GMV, health, KYC gate, commission, treasury, refunds, GST audit, expansion, approvals, compliance, digest |

## Running

```bash
python scripts/run_45_agents.py --all                 # Developer → Vendor → Staff → Owner, writes docs/operations/AGENT_45_STATUS_REPORT.md
python scripts/run_45_agents.py --division staff      # one division
python scripts/run_45_agents.py --agent V07           # one agent
python scripts/run_45_agents.py --agent D01 --repair  # regenerate docs/api/OPENAPI_REFERENCE.md after route changes
python scripts/run_45_agents.py --list
python scripts/run_45_agents.py --all --e2e           # also run the 13 Playwright tests in a real browser (starts the backend itself)
```

Run from the repository root with the backend virtual environment active (`pip install -r backend/requirements.txt`).
The frontend checks use `frontend/node_modules` when present (`cd frontend && npm ci`).
Agents run Developer → Vendor → Staff → Owner, and inside that order every agent runs after the agents in its
`depends_on`; a dependency on a later division or a cycle is reported as a roster error.

## Adding or changing an agent

1. Edit the agent file. Keep `verification_command` as `python scripts/run_45_agents.py --agent <ID>`.
2. A new probe needs a function registered with `@probe("name")` in `scripts/run_45_agents.py`; the `definition`
   check fails for unknown probe names.
3. Run the agent, then `--division <division>`, then `--all` before merging.
