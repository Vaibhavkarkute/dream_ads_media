# 45-Agent Status Report

Generated 2026-12-02 14:09 IST by `python scripts/run_45_agents.py --all --e2e` in 46s from `.claude/agents/`.

**45/45 agents HEALTHY / ACTIVE.** Backend pytest: 70 passed, 1 skipped in 6.16s. TypeScript: tsc --noEmit: 0 errors.

Execution order (Developer → Vendor → Staff → Owner, each agent after its `depends_on`): D01 → D03 → D04 → D05 → D07 → D06 → D08 → D02 → D09 → D10 → D11 → D12 → V01 → V02 → V03 → V04 → V05 → V06 → V07 → V08 → V09 → V10 → V11 → S01 → S02 → S03 → S04 → S05 → S06 → S07 → S08 → S09 → S10 → S11 → O01 → O02 → O03 → O04 → O05 → O06 → O07 → O08 → O09 → O10 → O11.

HEALTHY / ACTIVE means every check an agent owns passed against the current code: its files exist and compile, its
endpoints are registered, its frontend calls resolve, its pytest cases pass and its probes (which execute real code
against an isolated in-memory database) hold. It does not mean the go-live gates in
`docs/audits/PRODUCTION_ARCHITECTURE_AUDIT.md` are met; each agent's open boundaries are listed below.

## Vendor division (11/11 healthy)

| Agent | Status | Checks | Evidence |
|---|---|---|---|
| **V01** Vendor Onboarding & KYC Agent | HEALTHY / ACTIVE | 8/8 | **api_endpoints**: 6 endpoints registered; **frontend_calls**: owned UI files make no direct API calls; **tests**: 2 pytest cases pass; **vendor_registration_gate**: permit required → OTP verified → login refused while pending → approved login carries VENDOR/APPROVED |
| **V02** Hoarding & LED Inventory Agent | HEALTHY / ACTIVE | 8/8 | **api_endpoints**: 6 endpoints registered; **tests**: 3 pytest cases pass; **seed_inventory_contract**: 156 valid records, unique IDs; formats {'BL': 8, 'FL': 109, 'LED': 6, 'NL': 33}; **public_inventory_endpoint**: 156 public items; pagination, LED filter and 422 validation verified |
| **V03** Dynamic Rate Card & Pricing Agent | HEALTHY / ACTIVE | 9/9 | **api_endpoints**: 2 endpoints registered; **frontend_calls**: owned UI files make no direct API calls; **tests**: 5 pytest cases pass; **vendor_estimate_parity**: constants match settings (8% commission, 18% GST, state 27); 200 random baskets reconcile to the paisa; **live_listing_resolution**: a database-only listing prices, accepts a campaign request and a hold; an overlapping hold is refused |
| **V04** Slot Availability Calendar Agent | HEALTHY / ACTIVE | 10/10 | **api_endpoints**: 4 endpoints registered; **frontend_calls**: 1 API calls resolve to live routes; **tests**: 6 pytest cases pass; **booking_engine_overlap**: overlap rejected, maintenance block enforced, expired hold released and dates freed; **led_slot_capacity**: 12-slot loop: partial reservations fill exactly to capacity and the overflow is rejected; **live_listing_resolution**: a database-only listing prices, accepts a campaign request and a hold; an overlapping hold is refused |
| **V05** Vendor Booking Coordinator Agent | HEALTHY / ACTIVE | 9/9 | **api_endpoints**: 6 endpoints registered; **frontend_calls**: 1 API calls resolve to live routes; **tests**: 4 pytest cases pass; **booking_transition_graph**: 12 statuses, closed graph, terminal states sealed, refunds only from Cancelled, Confirmed, In Execution; **campaign_order_transition_contract**: UI statuses ['IN_REVIEW', 'QUOTATION_SENT'] are accepted and reachable; QUOTATION_SENT requires a final total |
| **V06** Vendor Partners Storefront Agent | HEALTHY / ACTIVE | 7/7 | **api_endpoints**: 1 endpoints registered; **frontend_calls**: 1 API calls resolve to live routes; **active_banner_window**: only Active, in-window banners for the placement (or all-sites) are public |
| **V07** Vendor GSTIN & Tax Split Agent | HEALTHY / ACTIVE | 11/11 | **api_endpoints**: 1 endpoints registered; **frontend_calls**: owned UI files make no direct API calls; **tests**: 5 pytest cases pass; **gst_place_of_supply_split**: 27→CGST+SGST, other states→IGST in GST service and pricing engine; both estimate UIs render the split; **sac_classification**: hoardings and DOOH → SAC 998366; static_hoarding=998366@18%, dooh_led=998366@18%, printing_mounting=998399@12%, creative_design=998361@18%; **gstin_validation**: format, state code and mod-36 check character enforced; signup inputs capped at 15 characters; **durable_ledger_numbering**: DA/2627/INV00001…DA/2627/INV00003, DA/2627/CRN00001; ≤16 chars; FY rolls on 1 April; 1,000 tax-inclusive splits reconcile exactly |
| **V08** Vendor Escrow & Payout Agent | HEALTHY / ACTIVE | 8/8 | **api_endpoints**: 1 endpoints registered; **tests**: 4 pytest cases pass; **payment_ledger_signature**: signed payment verified; replay, tampered signature, duplicate and forged webhook rejected; **vendor_payout_honesty**: payout amounts are null and payout_ledger_configured=false (no ledger yet) |
| **V09** Vendor Sales & Occupancy Analyst Agent | HEALTHY / ACTIVE | 8/8 | **api_endpoints**: 2 endpoints registered; **frontend_calls**: 1 API calls resolve to live routes; **tests**: 2 pytest cases pass; **vendor_dashboard_contract**: GET /vendor/dashboard satisfies VendorDashboardSnapshot (5 required keys); GET /vendor/map satisfies VendorMapSnapshot (4 required keys); pending vendors refused |
| **V10** Vendor Renewal & Alert Dispatcher Agent | HEALTHY / ACTIVE | 9/9 | **api_endpoints**: 2 endpoints registered; **frontend_calls**: owned UI files make no direct API calls; **tests**: 1 pytest cases pass; **notification_fanout**: role fan-out reaches exactly the role holders; inboxes isolated; only the recipient can mark read; **whatsapp_webhook_signature**: X-Hub-Signature-256 verified; forged and unprefixed signatures rejected |
| **V11** Vendor Issue & Review Responder Agent | HEALTHY / ACTIVE | 8/8 | **api_endpoints**: 5 endpoints registered; **frontend_calls**: 1 API calls resolve to live routes; **tests**: 3 pytest cases pass; **review_rules**: tenant, completion, rating-range and duplicate rules enforced; valid review accepted |

## Staff division (11/11 healthy)

| Agent | Status | Checks | Evidence |
|---|---|---|---|
| **S01** Field Staff Dispatcher Agent | HEALTHY / ACTIVE | 8/8 | **api_endpoints**: 1 endpoints registered; **frontend_calls**: 3 API calls resolve to live routes; **tests**: 1 pytest cases pass; **staff_workspace_permissions**: queues follow the permission matrix per role (installation_staff: none; sales_manager: ['enquiries']; finance_manager: ['payment_review']); customers refused |
| **S02** Flex & LED Mounting Coordinator Agent | HEALTHY / ACTIVE | 9/9 | **api_endpoints**: 2 endpoints registered; **frontend_calls**: 3 API calls resolve to live routes; **tests**: 1 pytest cases pass; **field_role_permissions**: installers: proof upload + campaign view only; LED ops manage slots; no field role touches payments, invoices or refunds; **led_slot_capacity**: 12-slot loop: partial reservations fill exactly to capacity and the overflow is rejected |
| **S03** QR Scan & Proof Auditor Agent | HEALTHY / ACTIVE | 8/8 | **api_endpoints**: 4 endpoints registered; **frontend_calls**: 1 API calls resolve to live routes; **tests**: 3 pytest cases pass; **qr_scan_contract**: GET /qr/DA-PUN-001 satisfies ScanResult (11 required keys); extra keys not typed: area_sqft, availability, campaign_end_date, campaign_start_date, current_advertiser, days_to_expiry, format_code, format_label, installation_cost, is_digital, is_immediate, lat, live_status, lng, map_pin_color, media_category, media_raw, min_booking_days, printing_cost, qty, remark, seq, sr_no, status, vendor_name, vendor_verified; unknown code → 404 |
| **S04** Illumination & LED Uptime Agent | HEALTHY / ACTIVE | 6/6 | **api_endpoints**: 2 endpoints registered; **automation_cycle**: full automation cycle ran (cycle_status, steps); all 6 LED assets have screen capacity |
| **S05** Site Maintenance & Issue Triage Agent | HEALTHY / ACTIVE | 9/9 | **api_endpoints**: 4 endpoints registered; **frontend_calls**: 1 API calls resolve to live routes; **tests**: 1 pytest cases pass; **issue_intake_flow**: issue filed (201) → owner+developer notified → queue restricted → resolved by developer; **booking_engine_overlap**: overlap rejected, maintenance block enforced, expired hold released and dates freed |
| **S06** Campaign Takedown & Expiry Agent | HEALTHY / ACTIVE | 7/7 | **api_endpoints**: 2 endpoints registered; **tests**: 1 pytest cases pass; **hold_expiry_reaper**: expired hold cancelled with history; live payment-review hold untouched |
| **S07** Public Enquiry & Lead Attribution Agent | HEALTHY / ACTIVE | 8/8 | **api_endpoints**: 5 endpoints registered; **frontend_calls**: 3 API calls resolve to live routes; **tests**: 1 pytest cases pass; **enquiry_attribution_guard**: public lead saved as source=public; manual lead attributed from the session (spoofed fields ignored); customers refused |
| **S08** Customer Booking Concierge Agent | HEALTHY / ACTIVE | 8/8 | **api_endpoints**: 5 endpoints registered; **frontend_calls**: 4 API calls resolve to live routes; **tests**: 2 pytest cases pass; **customer_scope_isolation**: customer endpoints return the caller's own data and refuse vendor scope (403) |
| **S09** AI Media Plan & Estimate Agent | HEALTHY / ACTIVE | 7/7 | **api_endpoints**: 1 endpoints registered; **frontend_calls**: owned UI files make no direct API calls; **tests**: 3 pytest cases pass; **ai_planner_budget**: 16 plans: approved inventory only; reported spend matches picks; all-in quote (commission + GST) within budget |
| **S10** Checkout & GST Invoice Follow-up Agent | HEALTHY / ACTIVE | 10/10 | **api_endpoints**: 9 endpoints registered; **frontend_calls**: owned UI files make no direct API calls; **tests**: 8 pytest cases pass; **gst_document_sequence**: 40 concurrent invoices numbered 0001–0040 without gaps; issued invoices immutable; **razorpay_webhook_guard**: forged/tampered signature → 400, missing event id → 400, first delivery recorded, replay → duplicate; **durable_ledger_numbering**: DA/2627/INV00001…DA/2627/INV00003, DA/2627/CRN00001; ≤16 chars; FY rolls on 1 April; 1,000 tax-inclusive splits reconcile exactly |
| **S11** Review Moderation & Staff SLA Agent | HEALTHY / ACTIVE | 9/9 | **api_endpoints**: 4 endpoints registered; **frontend_calls**: owned UI files make no direct API calls; **tests**: 2 pytest cases pass; **review_rules**: tenant, completion, rating-range and duplicate rules enforced; valid review accepted; **public_reviews_summary**: public review summary shape OK: average_mounting_quality_rating=0.0, average_rating=0.0, average_visibility_rating=0.0, total_verified_reviews=0 |

## Owner division (11/11 healthy)

| Agent | Status | Checks | Evidence |
|---|---|---|---|
| **O01** Executive GMV & Revenue Agent | HEALTHY / ACTIVE | 8/8 | **api_endpoints**: 2 endpoints registered; **frontend_calls**: 6 API calls resolve to live routes; **tests**: 4 pytest cases pass; **owner_dashboard_contract**: period=all satisfies OwnerDashboardSnapshot (12 required keys) for all 5 periods; zero sales on an empty ledger; invalid period and non-owner refused |
| **O02** Platform Health Monitoring Agent | HEALTHY / ACTIVE | 9/9 | **api_endpoints**: 3 endpoints registered; **frontend_calls**: 1 API calls resolve to live routes; **tests**: 1 pytest cases pass; **health_readiness_metrics**: liveness/readiness/metrics respond; Nginx restricts /metrics; **owner_monitoring_contract**: GET /owner/monitoring satisfies OwnerMonitoringSnapshot (4 required keys); non-owner refused |
| **O03** Vendor KYC & Listing Gatekeeper Agent | HEALTHY / ACTIVE | 8/8 | **api_endpoints**: 4 endpoints registered; **frontend_calls**: 6 API calls resolve to live routes; **tests**: 1 pytest cases pass; **owner_vendor_decision**: verify:vendors required (sales executive 403, vendor manager approves); listing queue needs manage:inventory |
| **O04** Commission & Margin Optimizer Agent | HEALTHY / ACTIVE | 7/7 | **api_endpoints**: 1 endpoints registered; **tests**: 1 pytest cases pass; **commission_policy**: commission 8% of media value only, linear, out-of-range rates rejected |
| **O05** Escrow & Treasury Approver Agent | HEALTHY / ACTIVE | 8/8 | **api_endpoints**: 4 endpoints registered; **frontend_calls**: 6 API calls resolve to live routes; **tests**: 3 pytest cases pass; **payment_review_permissions**: manage:payments holders: accounts_executive, admin, finance_employee, finance_manager, owner; sales refused, finance allowed; new proofs await approval |
| **O06** Refund & Cancellation Arbiter Agent | HEALTHY / ACTIVE | 9/9 | **api_endpoints**: 4 endpoints registered; **frontend_calls**: owned UI files make no direct API calls; **tests**: 3 pytest cases pass; **refund_guard**: ₹4,000 + ₹6,000 refunds against ₹10,000 accepted; over-refund, unknown payment and zero refunds rejected; **booking_transition_graph**: 12 statuses, closed graph, terminal states sealed, refunds only from Cancelled, Confirmed, In Execution |
| **O07** Master GST & GSTR Auditor Agent | HEALTHY / ACTIVE | 10/10 | **api_endpoints**: 2 endpoints registered; **tests**: 6 pytest cases pass; **gst_document_sequence**: 40 concurrent invoices numbered 0001–0040 without gaps; issued invoices immutable; **gst_ledger_reconciliation**: 300 random baskets (inclusive/exclusive, discounts, 5 states) reconcile line→document to the paisa; **sac_classification**: hoardings and DOOH → SAC 998366; static_hoarding=998366@18%, dooh_led=998366@18%, printing_mounting=998399@12%, creative_design=998361@18%; **durable_ledger_numbering**: DA/2627/INV00001…DA/2627/INV00003, DA/2627/CRN00001; ≤16 chars; FY rolls on 1 April; 1,000 tax-inclusive splits reconcile exactly |
| **O08** City Expansion & Map Strategist Agent | HEALTHY / ACTIVE | 7/7 | **api_endpoints**: 3 endpoints registered; **frontend_calls**: 3 API calls resolve to live routes; **inventory_geo_coverage**: all 156 coordinates inside Pune; 23 areas (top: Pimpri-Chinchwad 15, Kothrud / Karve Road 14, Aundh 13, Baner 13, Bavdhan / Sinhagad Road 11); 156 map pins vs 156 public listings |
| **O09** Enterprise Campaign & Banner Approver Agent | HEALTHY / ACTIVE | 8/8 | **api_endpoints**: 4 endpoints registered; **frontend_calls**: 6 API calls resolve to live routes; **campaign_order_transition_contract**: UI statuses ['IN_REVIEW', 'QUOTATION_SENT'] are accepted and reachable; QUOTATION_SENT requires a final total; **active_banner_window**: only Active, in-window banners for the placement (or all-sites) are public |
| **O10** Compliance & Audit Supervisor Agent | HEALTHY / ACTIVE | 9/9 | **api_endpoints**: 2 endpoints registered; **tests**: 2 pytest cases pass; **route_auth_sweep**: 72 protected operations reject anonymous calls with 401; 20 allowlisted public operations; **security_checklist_parity**: checklist matches code: access ≤15 min, refresh ≤7 d, PBKDF2 120,000, 11 staff roles; **developer_role_guard**: developer cannot grant owner/developer or change own roles; can grant built-in staff roles; non-developers refused |
| **O11** Daily Executive Digest Agent | HEALTHY / ACTIVE | 6/6 | **api_endpoints**: 2 endpoints registered; **owner_digest**: digest fields ['amount_received_inr', 'confirmed_booking_value_inr', 'gst_documents_issued', 'outstanding_balance_inr', 'task', 'total_assets', 'total_bookings', 'total_inventory']; only the owner can trigger the cycle |

## Developer division (12/12 healthy)

| Agent | Status | Checks | Evidence |
|---|---|---|---|
| **D01** FastAPI & OpenAPI Guardian Agent | HEALTHY / ACTIVE | 7/7 | **api_endpoints**: 4 endpoints registered; **tests**: 1 pytest cases pass; **route_table_integrity**: 91 OpenAPI operations, unique paths and operation IDs; **openapi_reference_sync**: docs/api/OPENAPI_REFERENCE.md and ENDPOINT_FLOW_ARCHITECTURE.md agree with the 91-operation route table |
| **D02** Developer Control Plane Agent | HEALTHY / ACTIVE | 8/8 | **api_endpoints**: 14 endpoints registered; **frontend_calls**: 16 API calls resolve to live routes; **developer_control_plane_contract**: 15 dashboard calls and every documented control-plane endpoint resolve; grant script compiles; **developer_role_guard**: developer cannot grant owner/developer or change own roles; can grant built-in staff roles; non-developers refused |
| **D03** Next.js App & BFF Proxy Agent | HEALTHY / ACTIVE | 8/8 | **api_endpoints**: 6 endpoints registered; **frontend_calls**: owned UI files make no direct API calls; **bff_contract**: 5 auth actions + logout map to POST routes; HttpOnly/Strict cookies; proxy exports 5 methods; middleware guards all 5 portals; **frontend_call_sweep**: 88 API call sites in 15 files resolve to live routes with the right method; **internal_links**: 91 internal links/navigations resolve across 17 app routes; **legacy_prototype_redirects**: 5 archived public/*.html prototypes redirect to live routes |
| **D04** TypeScript API Client Sync Agent | HEALTHY / ACTIVE | 7/7 | **api_endpoints**: 3 endpoints registered; **frontend_calls**: 47 API calls resolve to live routes; **api_client_route_sync**: 47 api-client calls resolve (method + path); **inventory_type_contract**: GET /inventory item satisfies MediaAsset (26 required keys); extra keys not typed: campaign_end_date, campaign_start_date, current_advertiser, days_to_expiry, live_status, map_pin_color, media_raw, seq; **typescript_typecheck**: tsc --noEmit: 0 errors |
| **D05** PostgreSQL & Alembic Migration Agent | HEALTHY / ACTIVE | 9/9 | **api_endpoints**: 1 endpoints registered; **tests**: 1 pytest cases pass; **migration_chain**: linear chain of 10: 001_initial_schema → 010_durable_payments_and_reviews; **migration_model_parity**: upgrade head → 010_durable_payments_and_reviews; no model/migration differences, no duplicate foreign keys, no reflection warnings; **seed_idempotency**: RBAC seed idempotent: roles/permissions/bindings (17, 53, 98) after one and two runs |
| **D06** DB Backup & Repo Hygiene Agent | HEALTHY / ACTIVE | 10/10 | **api_endpoints**: 2 endpoints registered; **repo_hygiene**: no __pycache__ on disk; no caches, local databases, build info, test results or .env tracked; .gitignore covers them; **shell_syntax**: bash -n passes: scripts/backup_db.sh, scripts/bootstrap_prod.sh, scripts/cleanup_repository.sh; **seed_data_integrity**: 156 seed rows complete and labelled as demo data; **hold_expiry_reaper**: expired hold cancelled with history; live payment-review hold untouched; **worker_db_jobs**: expire_auth_artifacts → {'sessions_revoked': 1, 'refresh_tokens_revoked': 0, 'otp_challenges_expired': 1}; release_expired_booking_holds runs against the current schema; **orphan_guard**: 67 foreign-key columns, no unguarded *_id columns; orphan insert rejected; foreign_key_check clean after RBAC seed, auth-artifact expiry and stale-hold release |
| **D07** Redis Queue & Worker Lead Agent | HEALTHY / ACTIVE | 9/9 | **api_endpoints**: 1 endpoints registered; **tests**: 2 pytest cases pass; **worker_db_jobs**: expire_auth_artifacts → {'sessions_revoked': 1, 'refresh_tokens_revoked': 0, 'otp_challenges_expired': 1}; release_expired_booking_holds runs against the current schema; **compose_worker_entrypoint**: worker module imports with main(); both compose files start it; **hold_expiry_reaper**: expired hold cancelled with history; live payment-review hold untouched |
| **D08** Auth, OTP & 5-Role RBAC Agent | HEALTHY / ACTIVE | 11/11 | **api_endpoints**: 6 endpoints registered; **frontend_calls**: 2 API calls resolve to live routes; **tests**: 9 pytest cases pass; **jwt_integrity**: valid token decodes; forged payload, alg=none, refresh-as-access, expired and garbage tokens rejected; revoked session → 401; **role_scope_matrix**: 17 roles scoped; customer/vendor/owner/staff/developer separated; owner:* only on owner; middleware gates match; **auth_form_flows**: AuthForm actions ['request-otp', 'signin', 'signup', 'verify-otp'] map to the BFF; reset purpose kept on both entry points; OTP reset end-to-end; unknown emails not enumerated; **account_lockout**: 5 failures lock password sign-in for 15 min (429 + Retry-After), even with the right password |
| **D09** Pytest Regression Gatekeeper Agent | HEALTHY / ACTIVE | 6/6 | **api_endpoints**: 3 endpoints registered; **pytest_full_suite**: 70 passed, 1 skipped in 6.16s — test_api_endpoint_checkpoints.py 9, test_auth_otp.py 8, test_dashboard_accuracy.py 3, test_marketplace.py 16, test_pricing_accuracy.py 3, test_production_upgrade.py 32; **ci_runs_full_suite**: CI runs `pytest backend/tests` with pinned ruff; local ruff check passes |
| **D10** Playwright E2E & Origin Verifier Agent | HEALTHY / ACTIVE | 5/5 | **api_endpoints**: 5 endpoints registered; **frontend_calls**: owned UI files make no direct API calls; **playwright_inventory**: 13 tests in 3 specs listed; 11 navigations and 40 mocked API paths match live routes; browser run: 13 tests passed in /usr/bin/google-chrome; started FastAPI on http://127.0.0.1:8013/api/v1 against a migrated, RBAC-seeded scratch database |
| **D11** Docker, Nginx & Standalone Lead Agent | HEALTHY / ACTIVE | 6/6 | **api_endpoints**: 2 endpoints registered; **compose_nginx_consistency**: compose services and commands consistent; nginx upstreams {'frontend_upstream': 'frontend:3000', 'backend_upstream': 'backend:8000'}; auth/proxy locations present; **dockerfile_hardening**: Dockerfile.backend: USER appuser, HEALTHCHECK; Dockerfile.frontend: USER node, HEALTHCHECK; **standalone_script_syntax**: node --check passes; npm run build copies standalone assets |
| **D12** Terraform AWS & CI/CD Lead Agent | HEALTHY / ACTIVE | 6/6 | **api_endpoints**: 2 endpoints registered; **terraform_static**: 26 resources, 14 variables, one provider and terraform block, all references resolve; `terraform validate` not run (terraform CLI not installed); **ci_workflow_lint**: jobs ['backend', 'deploy-ecs', 'frontend', 'image', 'security']; frontend gates lint/build/e2e; ECS deploy opt-in; read-only default token; **shell_syntax**: bash -n passes: scripts/backup_db.sh, scripts/bootstrap_prod.sh, scripts/cleanup_repository.sh |

## Open findings

- None. Every selected agent passed all of its checks.

## Not executed in this environment

- **D12 · terraform_static**: 26 resources, 14 variables, one provider and terraform block, all references resolve; `terraform validate` not run (terraform CLI not installed)

## Known boundaries (not defects; tracked go-live work)

- **D01**: Docs are disabled in production (`docs_url=None`); the reference file is the published contract.
- **D03**: Rendering correctness is covered by D10 (Playwright), not here.
- **D04**: Types are hand-written; generating them from OpenAPI would remove this class of drift.
- **D05**: Parity runs on SQLite in every orchestrator pass. Revision `010` was also verified on PostgreSQL 16 (fresh `upgrade head` and upgrade from 009 with data, then downgrade and re-upgrade); re-run `alembic upgrade head && alembic check` against staging before each release.
- **D07**: Hold expiry, the booking lifecycle (Confirmed → In Execution → Completed) and T-7/T-1 reminders are durable and idempotent. A general-purpose outbox with leases and a dead-letter queue is still open (production audit P1).
- **D06**: Backups are only as good as restore tests; schedule a restore rehearsal in staging.
- **D08**: A locked existing account answers 429 while an unknown email answers 401, a deliberate trade-off so real users learn why sign-in is refused. Staff MFA relies on WhatsApp OTP; TOTP or hardware-key MFA is not implemented.
- **D02**: Request logs are an in-memory ring of 1,000 events per process.
- **D09**: `test_concurrent_invoice_allocation_and_double_booking_on_postgres` runs only when `TEST_DATABASE_URL` points at PostgreSQL (it is skipped on SQLite); give CI a PostgreSQL service so it runs on every push.
- **D10**: Browser execution runs only with `--e2e`; without it the report records the browser run as not executed, never as passed. The marketplace and portal specs mock `/api/backend/*` responses; the auth-origin specs are the ones that reach the real backend.
- **D11**: Base images are tag-pinned, not digest-pinned (production audit P1).
- **D12**: Terraform does not yet define ECS task definitions, load balancer, DNS/TLS, Redis, alarms or task IAM policies (see the runbook). `.github/workflows/production.yml` deploys to GitHub Pages; review whether it is still wanted alongside the ECS pipeline.
- **V01**: Identity documents and bank details are collected outside the app by design; there is no document-upload KYC model beyond `VendorDocument` metadata. OTP delivery in staging/production needs the WhatsApp template credentials; locally use `DEV_OTP_ECHO=true` only.
- **V02**: Photo upload needs a configured private S3 bucket; without it the presign endpoint answers `available: false` instead of inventing a URL.
- **V03**: Lighting/illumination surcharges and seasonal rate rules are not modelled (`MediaPricing` has no such fields). Add a migration and engine inputs before exposing them; do not hard-code them in the UI.
- **V04**: Holds lock the placement row and re-check overlaps in the same transaction; a concurrent PostgreSQL test shows exactly one of four racing holds wins. A database exclusion constraint on (asset, date range) would add a second line of defence.
- **V05**: A campaign order is a priced request, not a confirmed booking; payment and reservation require the checkout/hold flow and finance review. Manual status changes (`POST /bookings/{booking_id}/status`) may only set In Execution, Completed or Cancelled; confirmation and refunds come from the payment and refund flows.
- **V06**: Banner image URLs are not proxied; production should use a controlled CDN/object-storage domain.
- **V07**: `printing_mounting` uses SAC 998399 at 12% in the legacy estimate catalogue; have the company's CA confirm it. Campaign invoices are issued under SAC 998366 at 18%. Place of supply is the state code in the customer's GSTIN; unregistered customers are taxed in the supplier state. Have the CA confirm this for unregistered out-of-state advertisers.
- **V08**: Customer payments are durable (`payments`, one row per booking). There is no escrow or vendor payout ledger yet; net settlements need an approved payout policy before they can be shown.
- **V09**: Yield per square foot and seasonality are not computed; occupancy reflects booking records present in the database.
- **V10**: Renewal reminders are durable in-app notifications sent once each at T-7 and T-1 (keyed in `message_delivery_logs`). WhatsApp and email delivery need provider credentials.
- **V11**: A vendor can post one public reply per review; changing it goes through support. Site issue reports still use the developer issue queue.
- **S01**: There is no persisted per-person task assignment or zone model; queues are shared counts. Assignments in `StaffManagementService` are process-local.
- **S02**: Installation scheduling, crew calendars and creative rotation playlists are not modelled.
- **S03**: Viewing proof photos needs private S3 storage; GPS is optional and not yet cross-checked against the placement coordinates.
- **S04**: There is no illumination-check or screen-uptime log model or device telemetry feed. Uptime reporting needs a data source (player heartbeat/CMS) before it can be shown.
- **S05**: Issues use the developer issue queue; there is no separate field-maintenance work order with SLA timers.
- **S06**: Physical de-mounting tasks are not modelled; the worker moves bookings to Completed after the end date and invites the customer to review.
- **S07**: Lead scoring and round-robin assignment are not implemented.
- **S08**: The public map is a schematic coordinate view, not a street-tile map.
- **S09**: The planner is a deterministic grounded heuristic, not a trained model; it has no audience or footfall data.
- **S10**: Online payment needs Razorpay keys and the webhook configured (runbook); without keys the customer sees cash and bank transfer only. Tax invoices print from the customer portal (browser print to PDF); server-side PDF files are not generated.
- **S11**: There are no SLA timers or turnaround targets in the data model; SLA reporting needs those inputs first.
- **O01**: Collected revenue, receivables and invoice GST come from the durable ledger. The dashboard's legacy `runtime_sales` block reads the in-memory demo kernel and stays empty for real bookings.
- **O02**: Metrics are per process; production needs Prometheus aggregation, alert rules and retention.
- **O03**: Rejection reasons and document checklists are free text; there is no structured KYC checklist model.
- **O04**: Commission tiers, surge pricing and discount approval workflows are not implemented; they need a policy table and owner approval flow.
- **O05**: Proof approval is live; releasing a vendor payout after approval still needs a payout ledger and an approved policy.
- **O06**: Cancellation fee schedules are a business policy and are not modelled; finance enters the refund amount, capped at the verified, not-yet-refunded balance.
- **O07**: The GST register CSV covers tax invoices and credit notes for GSTR-1 preparation; GSTR-3B summaries and e-invoicing (IRN/QR) are not generated.
- **O08**: There is no search-demand dataset; expansion analysis covers supply only until search analytics are stored.
- **O09**: There is no value threshold that forces owner approval for large campaigns; add one to the order policy if required.
- **O10**: MFA for staff relies on WhatsApp OTP; hardware-key or TOTP MFA is not implemented.
- **O11**: Digest delivery to WhatsApp/email needs provider credentials; in-app notifications work without them.

## Working-tree changes (uncommitted)

- `.claude/agents/developer/d05-postgres-alembic-migration.md` — modified
- `.claude/agents/developer/d07-redis-queue-worker-lead.md` — modified
- `.claude/agents/developer/d08-auth-otp-5role-rbac.md` — modified
- `.claude/agents/developer/d09-pytest-regression-gatekeeper.md` — modified
- `.claude/agents/owner/o01-executive-gmv-revenue.md` — modified
- `.claude/agents/owner/o05-escrow-treasury-approver.md` — modified
- `.claude/agents/owner/o06-refund-cancellation-arbiter.md` — modified
- `.claude/agents/owner/o07-master-gst-gstr-auditor.md` — modified
- `.claude/agents/staff/s03-qr-scan-proof-auditor.md` — modified
- `.claude/agents/staff/s06-campaign-takedown-expiry.md` — modified
- `.claude/agents/staff/s08-customer-booking-concierge.md` — modified
- `.claude/agents/staff/s09-ai-media-plan-estimate.md` — modified
- `.claude/agents/staff/s10-checkout-gst-invoice-followup.md` — modified
- `.claude/agents/staff/s11-review-moderation-staff-sla.md` — modified
- `.claude/agents/vendor/v03-dynamic-rate-card-pricing.md` — modified
- `.claude/agents/vendor/v04-slot-availability-calendar.md` — modified
- `.claude/agents/vendor/v05-vendor-booking-coordinator.md` — modified
- `.claude/agents/vendor/v07-vendor-gstin-tax-split.md` — modified
- `.claude/agents/vendor/v08-vendor-escrow-payout.md` — modified
- `.claude/agents/vendor/v10-vendor-renewal-alert-dispatcher.md` — modified
- `.claude/agents/vendor/v11-vendor-issue-review-responder.md` — modified
- `.dockerignore` — modified
- `.env.example` — modified
- `.gitignore` — modified
- `README.md` — modified
- `backend/app/api/auth.py` — modified
- `backend/app/api/routes.py` — modified
- `backend/app/api/v1/bookings.py` — modified
- `backend/app/api/v1/campaign_orders.py` — modified
- `backend/app/api/v1/customer.py` — modified
- `backend/app/api/v1/inventory.py` — modified
- `backend/app/api/v1/owner.py` — modified
- `backend/app/api/v1/payments.py` — added
- `backend/app/api/v1/pricing.py` — modified
- `backend/app/api/v1/vendor.py` — modified
- `backend/app/cli.py` — modified
- `backend/app/core/config.py` — modified
- `backend/app/core/security.py` — modified
- `backend/app/models/entities.py` — modified
- `backend/app/services/dashboard_service.py` — modified
- `backend/app/services/ledger_service.py` — added
- `backend/app/services/live_inventory.py` — added
- `backend/app/services/razorpay_gateway.py` — added
- `backend/app/workers/worker.py` — modified
- `backend/migrations/env.py` — modified
- `backend/migrations/versions/010_durable_payments_and_reviews.py` — added
- `backend/tests/test_production_upgrade.py` — modified
- `docs/api/OPENAPI_REFERENCE.md` — modified
- `docs/architecture/ENDPOINT_FLOW_ARCHITECTURE.md` — modified
- `docs/architecture/SECURITY_CHECKLIST.md` — modified
- `docs/audits/PRODUCTION_ARCHITECTURE_AUDIT.md` — modified
- `docs/deployment/PRODUCTION_RUNBOOK.md` — modified
- `docs/operations/AGENT_45_STATUS_REPORT.md` — modified
- `frontend/app/customer-portal/invoices/[id]/page.tsx` — added
- `frontend/components/billing/tax-invoice.tsx` — added
- `frontend/components/portal/booking-reviews.tsx` — added
- `frontend/components/portal/customer-dashboard.tsx` — modified
- `frontend/components/portal/customer-order-card.tsx` — modified
- `frontend/components/portal/developer-dashboard.tsx` — modified
- `frontend/components/portal/finance-operations.tsx` — added
- `frontend/components/portal/notification-inbox.tsx` — modified
- `frontend/components/portal/operations-review.tsx` — added
- `frontend/components/portal/owner-dashboard.tsx` — modified
- `frontend/components/portal/owner-monitoring.tsx` — modified
- `frontend/components/portal/staff-dashboard.tsx` — modified
- `frontend/components/portal/vendor-dashboard.tsx` — modified
- `frontend/lib/api-client.ts` — modified
- `infrastructure/docker/nginx.conf` — modified
- `scripts/run_45_agents.py` — modified
- `frontend/app/icon.svg` — new
- `frontend/lib/server-time.ts` — new
- `run-local.sh` — new

## Commands

```bash
python scripts/run_45_agents.py --all                    # everything, writes this report
python scripts/run_45_agents.py --division vendor        # vendor | staff | owner | developer
python scripts/run_45_agents.py --agent S03              # one agent
python scripts/run_45_agents.py --agent D01 --repair     # regenerate docs/api/OPENAPI_REFERENCE.md
python scripts/run_45_agents.py --all --e2e              # also run Playwright in a real browser
cd backend && pytest -q                                  # backend suites only
docker compose up --build                                # full local stack (Compose v1: docker-compose up --build)
```
