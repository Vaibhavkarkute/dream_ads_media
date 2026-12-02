# DreamsAdverstings production architecture audit

**Assessment date:** 2026-11-24  
**Scope:** Next.js App Router, FastAPI, SQLAlchemy/Alembic, Razorpay, WhatsApp, GST, QR/reviews, portal RBAC, Docker/Nginx, Terraform, CI/CD.

## Executive assessment

The codebase has useful domain prototypes and a deployable container foundation, but it is **not yet safe to treat as a production marketplace**. Authentication and selected operational entities now use PostgreSQL, while the campaign/booking/payment/inventory kernel is still process-local. Scaling API replicas before replacing those in-memory services will cause data divergence and allows booking/payment state to disappear on restart. Deploy to a controlled staging environment first; production launch requires the P0 work below.

## Basic findings

| Area | Finding | Priority / action |
|---|---|---|
| Secrets | `.env.example` is safe to distribute; secrets must come from an operator-managed secret store. | P0: rotate every real credential ever committed or shared; inject values at runtime. |
| Authentication | Owner bootstrap is single-use; portal users, OTP challenges, sessions, and refresh rotation are persisted. | P0: set up WhatsApp template delivery, validate rate limits behind the actual proxy, and exercise account recovery before launch. |
| RBAC | API authorization uses server-side role/permission checks; UI middleware is only a navigation gate. | P0: keep authorization on every API endpoint; test all staff roles and object ownership. |
| Containers | Backend/frontend images use non-root runtime users and health checks; production Compose runs migrations as a one-off service. | P1: pin base images by digest and test the release on the target host. |
| Network | Nginx enforces TLS and rate limits and restricts `/metrics`. | P0: provide real certificates, review trusted proxy CIDRs, and validate CSP against the deployed frontend. |

## Intermediate findings

- Authentication state is durable, but older compatibility authentication code and process-local authorization services remain. Inventory the call graph and remove bypass paths after migration.
- OTP delivery currently supports a WhatsApp template provider; delivery failure aborts a new registration. Add a durable outbox and retry policy before relying on it at scale.
- Database row locks and an expiry worker exist for database-backed booking holds, but the main campaign/order path still relies on in-memory kernel data. The API is not horizontally consistent yet.
- Payment webhook metrics exist, but webhook event/idempotency records are not fully durable. Never enable live payments until provider event IDs and invoice-number allocation are transactionally unique in PostgreSQL.
- S3 configuration is enforced in production, but storage adapters and every upload/QR/PDF path must be migrated and verified to avoid local-disk URLs.
- Request IDs, JSON request logs, readiness, and Prometheus metrics are present. Metrics counters are process-local; aggregate them with Prometheus and add alert rules, dashboards, retention, and redaction review.

## Advanced / scale findings

1. **Booking consistency (P0):** implement a PostgreSQL exclusion constraint or locked availability rows for asset/date ranges, transactionally create a 15-minute hold, and enforce a unique idempotency key. App-level checks alone do not prevent races.
2. **Payment and GST (P0):** persist webhook event IDs with a unique constraint; verify HMAC over the raw request bytes; make invoice numbers unique and allocate them in a transaction; reconcile Razorpay settlement/refund state.
3. **Durable marketplace data (P0):** move inventory, campaigns, booking status, media availability, invoice state, and notifications off the process-local compatibility kernel. Add migration/backfill, rollback plan, and data ownership boundaries.
4. **Work queues (P1):** worker currently handles durable expiry/session cleanup and failure records; notification reminders and inventory state transitions need durable jobs/outbox, leases, retry limits, and dead-letter handling.
5. **Infrastructure (P1):** Terraform is an AWS foundation, not a one-command production environment. Review CIDRs, NAT cost, TLS certificate/DNS ownership, task roles, secrets injection, autoscaling, alarms, backups, and restore testing in the target account.
6. **Release safety (P1):** schema migrations must be backward compatible (expand/migrate/contract); deploy immutable image tags; only roll back application images when a forward migration remains compatible.
7. **Privacy (P1):** OTP codes and passwords must never enter logs; define retention/deletion for contact, GST, vendor permit, and billing data; audit access to sensitive records.

## Go-live gates

- Complete PostgreSQL repositories and remove process-local state from booking, payments, inventory, campaigns, and invoices.
- Verify Razorpay raw-body webhook signature and durable idempotency under duplicate/concurrent delivery.
- Use S3 for every customer-visible file and verify presigned URL permissions/expiry.
- Configure secrets, TLS, WAF/network policy, backups and restore, monitoring/alerts, and incident ownership.
- Run the CI checks against staging, complete browser E2E and concurrency/payment acceptance scenarios, and perform a rollback rehearsal.


## Status update — 2026-12-02

| Go-live gate | Status | Evidence |
|---|---|---|
| Booking consistency (P0) | **Done** for API paths: holds lock the placement row and check overlaps in one transaction; lapsed holds in both hold states are released by the worker. | `bookings.py`, `campaign_orders.py`, `worker.py`; PostgreSQL race test (exactly one of four concurrent holds wins). |
| Payment and GST (P0) | **Done**: webhook verifies HMAC over raw bytes and stores event ids uniquely; invoice/credit-note numbers are allocated transactionally per financial year; refunds are capped and issue credit notes. | `payments.py`, `ledger_service.py`, migration `010`; 16-way concurrent numbering test on PostgreSQL. |
| Durable marketplace data (P0) | **Done** for bookings, payments, invoices, refunds, reviews and notifications. Pricing, campaign requests and holds resolve live database listings; the in-memory kernel only serves illustrative fixtures that can never be held or paid. | `live_inventory.py`; regression test `test_live_database_listing_can_be_priced_requested_and_reserved`. |
| Work queues (P1) | **Partly done**: durable lifecycle jobs and idempotent reminders run in the worker; a general outbox with leases and a dead-letter queue is still open. | `worker.py`, `message_delivery_logs` keys. |
| Infrastructure (P1) | Open: ECS task definitions, load balancer, DNS/TLS, Redis, alarms and task IAM still need provisioning. | `docs/deployment/PRODUCTION_RUNBOOK.md` |
| Schema parity on PostgreSQL | **Done**: fresh `upgrade head` and upgrade from 009 with data both compare clean on PostgreSQL 16 and SQLite; downgrade/re-upgrade verified. | migration `010_durable_payments_and_reviews` |
