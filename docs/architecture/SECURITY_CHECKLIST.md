# Production Security Checklist

Each item states what the code enforces today and where it is verified. `[x]` means implemented and covered by code or tests in this repository; `[ ]` means partial or not yet in place. Agent **O10** (`python scripts/run_45_agents.py --agent O10`) re-checks the numeric claims below against `backend/app/core/config.py` and `backend/app/core/security.py`, so this file fails verification if it drifts from the code.

## Identity and sessions

- [x] **Password hashing**: PBKDF2-HMAC-SHA256 with **120,000 iterations** and a per-user random 16-byte salt (`security.hash_password`). The iteration count is stored in each hash, so it can be raised without invalidating existing passwords. Recommendation: raise toward the current OWASP guidance for PBKDF2-SHA256 in a planned change.
- [x] **JWT strategy**: HS256 only; access tokens live at most **15 minutes** (`ACCESS_TOKEN_EXPIRE_MINUTES`, validated `le=15`) and refresh tokens at most **7 days** (`REFRESH_TOKEN_EXPIRE_DAYS`, validated `le=7`), signed with separate keys and carrying a `jti`.
- [x] **Database-bound sessions**: an access token is accepted only while its `user_sessions` row is unrevoked, unexpired and matches the account and portal scope (`dependencies.get_current_active_user`).
- [x] **Password lockout**: after `LOGIN_MAX_FAILED_ATTEMPTS` (default **5**) wrong passwords an account's password sign-in is refused for `LOGIN_LOCKOUT_MINUTES` (default **15**) with HTTP 429 and `Retry-After`, even if the next password is right; a correct password resets the counter (`api/auth.py`; `test_password_lockout_after_repeated_failures`, agent D08 probe `account_lockout`). A locked existing account answers 429 where an unknown email answers 401; that trade-off favours telling real users why they cannot sign in.
- [x] **Phone OTP**: codes are stored hashed, expire after 5 minutes, allow 5 attempts, at most 3 requests per 10 minutes per account, and only the latest code verifies (`api/auth.py`; `tests/test_auth_otp.py`). The local bypass code is ignored in production (`test_local_bypass_code_is_ignored_in_production`).
- [x] **Browser token handling**: tokens never reach JavaScript. The Next.js `/api/auth/[action]` route sets them as `HttpOnly`, `SameSite=Strict`, `Secure` (outside loopback) cookies, and rejects cross-site requests. `/api/backend/[...path]` attaches the access token server-side; `SameSite=Strict` keeps cross-site requests from carrying it.
- [x] **Single owner**: the owner account is created only by the one-time `python -m app.cli bootstrap-owner` command; a second bootstrap is rejected (`test_prod_01_single_owner_invariant`).

## Authorization

- [x] **Role-based access control** is enforced server-side from the checked-in matrix `ROLE_PERMISSIONS`. Staff roles (11): `owner`, `sales_manager`, `sales_executive`, `finance_manager`, `accounts_executive`, `inventory_manager`, `led_operations_manager`, `vendor_manager`, `campaign_manager`, `installation_staff`, `customer_support`. Account roles: `developer`, `vendor`, `customer`. Legacy compatibility roles `admin`, `sales_employee` and `finance_employee` remain in the matrix and map to the STAFF scope.
- [x] **Portal scopes**: `CUSTOMER`, `VENDOR`, `STAFF`, `ADMIN`. They are checked by FastAPI dependencies (`require_portal_scope`, `require_permission`) and, for navigation only, by `frontend/middleware.ts`. Vendors also need `kyc_status=APPROVED`.
- [x] **Developer separation**: the `developer` role has only `developer:*` permissions, cannot grant or revoke `owner`/`developer`, and cannot change its own roles (`docs/architecture/DEVELOPER_CONTROL_PLANE.md`).
- [x] **Tenant isolation**: customers and vendors read only their own bookings, orders and assets (`test_13_customer_data_isolation`, `test_14_vendor_data_isolation`).
- [x] **Vendor verification gate**: unverified vendors and `Pending Verification` assets are excluded from public inventory (`test_04_inventory_management_and_vendor_verification_gate`).

## Money and tax

- [x] **Authoritative backend pricing**: the server computes display, installation, printing, commission and GST with `Decimal` and half-up paise rounding (`pricing_engine.calculate_quotation_pricing`; `tests/test_pricing_accuracy.py`). Client totals are never trusted.
- [x] **GST place of supply**: intra-state supply (state code 27) is split into CGST+SGST and inter-state supply into IGST. Outdoor hoardings and DOOH screens are classified under SAC **998366** (sale of other advertising space) (`test_outdoor_media_uses_sac_998366_not_internet_advertising`).
- [x] **Razorpay signatures and webhooks**: `POST /api/v1/payments/razorpay/webhook` verifies HMAC-SHA256 over the exact raw request bytes with `RAZORPAY_WEBHOOK_SECRET` (constant-time compare), requires `X-Razorpay-Event-Id`, and stores every event id in `webhook_events` (unique), so replays and concurrent duplicates are applied once across restarts and replicas. Checkout callbacks verify `HMAC(order_id|payment_id, key secret)`. The captured amount must equal the quote in paise. (`api/v1/payments.py`, `services/razorpay_gateway.py`; agent probe `razorpay_webhook_guard`; tests `test_online_payment_checkout_signature_and_webhook_are_idempotent`, `test_webhook_settles_without_browser_and_rejects_amount_mismatch`.)
- [x] **Durable ledgers**: booking holds, verified payments, GST tax invoices, credit notes and refunds are database records written in one transaction (`services/ledger_service.py`). Invoice and credit-note numbers are allocated from `document_sequences` under a row lock (unique, gap-free, per financial year, ≤16 characters for GST Rule 46); concurrent allocation and double-booking are tested against PostgreSQL (`test_concurrent_invoice_allocation_and_double_booking_on_postgres`). The legacy in-memory kernel now only serves the illustrative demo fixtures, which cannot be held or paid.

## Files, transport and operations

- [x] **Upload hardening**: extension allowlist (`.jpg`, `.jpeg`, `.png`, `.webp`, `.pdf`, `.tif`, `.tiff`), MIME/extension match, no path components, a 10 MB ceiling, and short-lived presigned S3 PUT URLs (`MarketplacePlatformKernel.validate_file_upload`; `test_11_file_upload_restrictions`).
- [x] **Edge controls**: Nginx enforces TLS 1.2+, HSTS, CSP and security headers, rate limits auth (5/min) and API (30/s) traffic, and restricts `/metrics` to internal networks (`infrastructure/docker/nginx.conf`).
- [x] **Production configuration guard**: the API refuses to start in production without independent signing keys, Razorpay and WhatsApp secrets, and a valid `COMPANY_GSTIN` whose state code matches `COMPANY_STATE_CODE` (`Settings.validate_production`).
- [ ] **Secrets rotation**: rotate any credential that has ever been stored in a local `.env` or shared outside the secret manager before go-live.
