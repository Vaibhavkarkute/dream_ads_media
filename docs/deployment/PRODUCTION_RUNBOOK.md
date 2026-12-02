# Production and staging runbook

The source directory is named `dreamsadverstings`. To rename an existing checkout safely, stop its running processes, then run `mv "dreamsadverstings 6" dreamsadverstings` from the directory containing the project. Review your editor workspace file after the rename.

## Requirements

Docker Engine with Compose v2, PostgreSQL 15+, Redis 7+, a public HTTPS hostname and trusted TLS certificate, a private S3 bucket, Razorpay credentials, and an approved WhatsApp OTP template. Production values are delivered via AWS Secrets Manager or an equivalent secret manager and rendered into a protected runtime environment file. Never commit `.env` or paste secrets into tickets.

For the Terraform foundation, pre-create the encrypted state bucket and DynamoDB lock table, then initialize with `terraform -chdir=infrastructure/terraform init -backend-config="bucket=<state-bucket>" -backend-config="key=dreamsadverstings/production/terraform.tfstate" -backend-config="region=ap-south-1" -backend-config="dynamodb_table=<lock-table>" -backend-config="encrypt=true"`. Review the plan with the AWS account owner before applying. Terraform currently provisions networking, RDS, S3, Secrets Manager secret metadata, ECR repositories, logging, and an ECS cluster; task definitions, load balancer, DNS, TLS certificate, Redis, alarms, and task IAM policies must be provisioned and reviewed separately.

## Local development

1. Copy `.env.example` to `.env`; set local Postgres/Redis credentials and separate random development signing keys.
2. Install backend requirements in a virtual environment and frontend dependencies with `npm ci`.
3. Start services using `docker compose up --build` and apply migrations with `docker compose run --rm migrate`.
4. Set `DEV_OTP_ECHO=true` only in a local non-production environment to show OTPs in the API response. Never enable it in staging or production.
5. Bootstrap a local owner once: `cd backend && python -m app.cli bootstrap-owner`. Set `INITIAL_ADMIN_EMAIL`, `INITIAL_ADMIN_PASSWORD` (at least 16 characters), and `INITIAL_ADMIN_FULL_NAME` first. If no password is supplied, the command generates a random one and prints it once to stdout. Store it in a password manager.

There are no hard-coded shared demo credentials. Create customer and vendor test accounts through the signup UI/API and verify the phone using local OTP echo or the configured provider. Staff roles are provisioned in RBAC; an owner should assign staff accounts through an audited staff-management workflow before real use.

## Production owner bootstrap

1. Provision PostgreSQL, Redis, S3, DNS/TLS, and runtime secrets. Set `APP_ENV=production`, `DATABASE_URL`, independent 32+ character `JWT_SECRET_KEY`, `JWT_REFRESH_SECRET_KEY`, `QR_SIGNING_SECRET_KEY`, `OTP_SIGNING_SECRET`, trusted HTTPS `FRONTEND_URL`/`CORS_ALLOWED_ORIGINS`, S3 bucket, live Razorpay values, WhatsApp access/token/template values, and `INITIAL_ADMIN_EMAIL`, `INITIAL_ADMIN_PHONE`, `INITIAL_ADMIN_FULL_NAME`.
2. Keep `INITIAL_ADMIN_PASSWORD` out of persistent service environment if using one-time generation. Restrict command output access. If explicitly set, source it only from the secret manager and remove it after bootstrap.
3. Run `BOOTSTRAP_OWNER=true scripts/bootstrap_prod.sh` once for the first release. It backs up PostgreSQL, runs the single migration job, provisions the owner, starts services, and waits for readiness. A second bootstrap is rejected if an owner exists.
4. Store the generated password securely, remove bootstrap-only variables, and confirm owner sign-in with the WhatsApp OTP sent to the registered phone.

## Vendor review

Vendor signup creates a `Pending Verification` application and requires phone verification. Owner or staff with `verify:vendors` can inspect `GET /api/v1/owner/vendors/pending`, then decide with `PATCH /api/v1/owner/vendors/{user_id}/decision` and JSON `{"decision":"Approved"}` (or `Rejected` / `Under Review`). Sign-in remains blocked until approved. Protect these operations with MFA, audit logging, and a documented compliance checklist before exposing them to staff.

## Payments, GST invoices and refunds

1. Set `COMPANY_LEGAL_NAME`, `COMPANY_GSTIN`, `COMPANY_STATE_CODE` and `COMPANY_ADDRESS`; production refuses to start without a valid GSTIN. Keep `GST_DOCUMENT_PREFIX` at one or two characters so invoice numbers stay within GST Rule 46's 16 characters (`DA/2627/INV00001`). Have the company's CA confirm the SAC and rates before the first live invoice.
2. In the Razorpay dashboard create a webhook to `https://<host>/api/v1/payments/razorpay/webhook` with the secret in `RAZORPAY_WEBHOOK_SECRET`, subscribed to `payment.captured`, `order.paid`, `payment.failed`, `refund.processed` and `refund.failed`. Nginx must pass the request body unchanged (it does; the signature covers the raw bytes).
3. Test end to end in Razorpay test mode first: pay, then confirm one `payments` row and one `invoices` row per booking, and that replaying the webhook from the dashboard reports `duplicate`. Then switch `RAZORPAY_MODE=live` with live keys.
4. Finance works from the staff portal: payment verification (cash/bank), the refund desk (refunds are capped at the verified balance; processing issues a credit note) and the GST register CSV for GSTR-1 preparation. Invoices are immutable; corrections are credit notes.
5. The worker (`docker compose` service `worker`) releases lapsed holds, advances bookings to In Execution / Completed and sends renewal reminders every 30 seconds. The owner can trigger the same jobs with `POST /api/v1/automation/run-cycle`.

## Portal access

| Portal | Account creation | Gate |
|---|---|---|
| Owner Admin | One-time CLI bootstrap | Admin password plus WhatsApp OTP |
| Staff (11 roles) | Provision through owner/staff administration | Assigned role and API permission checks |
| Customer | Signup | Phone verification |
| Vendor | Signup + permit reference | Phone verification and owner compliance approval |

## Release / rollback

- Review image digest, migration diff, backups, and application logs before release.
- Run the migration job once, then roll out the immutable application images. Keep schema changes backward compatible across old/new app versions.
- Verify `https://<host>/api/v1/ready`, frontend routes, login, media access, checkout/webhook reconciliation, and Nginx `/metrics` access from the monitoring network.
- If health checks fail, restore the previous immutable app image and inspect migration compatibility. Restore the pre-migration database backup only after assessing writes made since deployment; a database restore can discard valid transactions.
- Schedule and test PostgreSQL point-in-time recovery and S3 lifecycle/version retention. Record incident owner and recovery time objective.

For the optional ECS GitHub Actions deployment, configure `ENABLE_AWS_ECS_DEPLOY=true`, `AWS_REGION`, `ECS_CLUSTER`, `ECS_MIGRATION_TASK_DEFINITION`, comma-separated `ECS_PRIVATE_SUBNETS`, `ECS_TASK_SECURITY_GROUP`, `ECS_BACKEND_SERVICE`, `ECS_FRONTEND_SERVICE`, `ECS_BACKEND_TASK_FAMILY`, `ECS_FRONTEND_TASK_FAMILY`, and public `HEALTH_URL` variables. Set `AWS_DEPLOY_ROLE_ARN` as a GitHub secret using an OIDC trust policy scoped to this repository and the `main` branch. The migration task must contain a container named `backend`; the service task definitions must contain `backend` and `frontend` containers and use the task roles that can read runtime secrets. ECS rollback restores the prior task definition revision if rollout or readiness fails.

## Operational caveat

Bookings, holds, payments (offline and Razorpay), webhook idempotency, GST invoice and credit-note numbering, refunds, the booking lifecycle and reviews are database-backed and tested against PostgreSQL, including concurrent allocation and double-booking. Before live transactions: configure the company GSTIN and Razorpay webhook (above), have the CA confirm tax treatment, run the staging acceptance flow, and complete the infrastructure items in `docs/audits/PRODUCTION_ARCHITECTURE_AUDIT.md` (load balancer, TLS, alarms, backups and restore rehearsal).
