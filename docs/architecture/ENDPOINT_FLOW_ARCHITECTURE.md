# Endpoint Architecture and Test Checkpoints

This is the route-level map for the DreamsAdverstings website and API. It was generated from the current FastAPI router registration and frontend call sites. Endpoint coverage is split into (1) safe request/response and authentication checkpoints that run in an isolated in-memory SQLite database, and (2) browser interaction tests that require a working Playwright browser runtime.

## Runtime architecture

```mermaid
flowchart LR
  Visitor[Advertiser / media owner / staff / owner]
  UI[Next.js pages and portal dashboards]
  AuthRoute[Same-origin Next.js auth route\n/api/auth/*]
  Proxy[Same-origin backend proxy\n/api/backend/*]
  Guard[Next middleware + FastAPI auth, scope and RBAC]
  API[FastAPI v1 routers\n/api/v1/*]
  Kernel[Domain services / compatibility kernel]
  DB[(SQLAlchemy database\nSQLite local · PostgreSQL production)]
  S3[(Private S3 object storage)]
  Providers[WhatsApp / Razorpay / external integrations]

  Visitor --> UI
  UI --> AuthRoute
  AuthRoute -->|validated same-origin request| API
  UI --> Proxy
  Proxy -->|HttpOnly access token forwarded as Bearer| API
  UI -->|presigned PUT for proof image| S3
  API --> Guard
  Guard --> API
  API --> Kernel
  API --> DB
  API -->|presign / verify object| S3
  Kernel --> Providers
```

`GET /api/v1/health` checks process liveness. `GET /api/v1/ready` checks database connectivity. API bearer tokens are accepted only if the account and token session are still active in the database. UI middleware also validates the access token before serving private portal pages; API dependencies independently enforce authentication, role permissions, and portal scope.

## Specific endpoint flows

### Customer request: `POST /api/v1/campaign-orders`

```mermaid
sequenceDiagram
  actor Customer
  participant UI as Inventory + campaign drawer
  participant Proxy as Next.js /api/backend proxy
  participant API as campaign_orders.create_campaign_order
  participant Guard as Customer scope + active session
  participant Pricing as Decimal pricing engine
  participant DB as CampaignOrderRequest table

  Customer->>UI: Select placements, dates, LED slots
  UI->>Proxy: POST /campaign-orders + idempotency key
  Proxy->>API: Forward request and access token
  API->>Guard: Verify account session and CUSTOMER scope
  Guard-->>API: Authorized customer claims
  API->>API: Validate dates, placements, duplicates and LED capacity
  API->>Pricing: Calculate indicative tax-inclusive quote
  Pricing-->>API: Quote totals and item breakdown
  API->>DB: Persist request and snapshots; enforce unique idempotency key
  DB-->>API: Saved request reference
  API-->>UI: 201 request + pricing; no hold or payment
  UI-->>Customer: Show request reference and indicative estimate
```

**Checkpoint:** routes are covered for anonymous rejection, route registration, and UI interaction intent. Existing business tests cover pricing arithmetic and idempotency-related service behavior. A request is not a confirmed booking. Campaign requests are SQL-backed; the primary booking hold and payment adapters still include process-local runtime state.

### Vendor listing approval: `POST /api/v1/vendor/assets` → `PATCH /api/v1/owner/media-assets/{asset_id}/decision`

```mermaid
sequenceDiagram
  actor Vendor
  actor Owner
  participant VendorUI as Vendor dashboard
  participant Proxy as Next.js same-origin API proxy
  participant VendorAPI as vendor.submit_vendor_asset
  participant ReviewAPI as owner.decide_media_asset
  participant DB as Media asset, pricing, availability tables
  participant Public as inventory.list_inventory

  Vendor->>VendorUI: Submit title, corridor, format, size, rate and pin
  VendorUI->>Proxy: POST /vendor/assets
  Proxy->>VendorAPI: Forward token and payload
  VendorAPI->>VendorAPI: Require approved VENDOR portal and linked profile
  VendorAPI->>DB: Insert listing, price and immediate availability
  VendorAPI-->>VendorUI: 201 Pending Verification
  Owner->>Proxy: PATCH /owner/media-assets/{id}/decision
  Proxy->>ReviewAPI: Forward owner/staff token
  ReviewAPI->>ReviewAPI: Require manage:inventory permission
  ReviewAPI->>DB: Change verification status
  Public->>DB: Read approved non-demo inventory for public search
  Public-->>VendorUI: Listing is discoverable only after approval
```

### Proof of display: `POST /api/v1/uploads/presign` → `PUT S3` → `POST /api/v1/vendor/bookings/{booking_code}/proof`

The browser asks the API for a constrained `proof_of_display` upload URL. The API checks role and file constraints. The browser PUTs bytes directly to the private S3 bucket. The vendor proof endpoint then checks vendor ownership, booking state, S3 object existence, and persists a pending-review proof record. Storage configuration and exact-origin bucket CORS are required. The API must verify the object before registering the proof.

### Staff workspace: `GET /api/v1/staff/workspace`

The staff dashboard requests the workspace through the same-origin proxy. The API validates the active user session and `STAFF` or `ADMIN` portal scope, loads server-owned roles and permission mapping, and returns only queue counts for permissions the role holds. These are shared totals: there is no per-user task assignment endpoint or personal work list yet.

### Estimate: `POST /api/v1/pricing/estimate`

The estimate tool sends asset IDs, duration, slots, and place-of-supply code. The API requires a customer/staff/admin scope, resolves each placement from approved inventory, validates LED slot constraints, runs the Decimal pricing engine, and returns a pro-forma estimate. It does not issue an invoice, take payment, or reserve availability.

## Endpoint checkpoint matrix

The marketplace endpoints documented in this checkpoint matrix were originally 39 operations; the developer control plane and public banner endpoints add 17 operations, bringing the API to **91 OpenAPI operations** after the public enquiries, map status, owner queue, vendor map/orders/enquiries, campaign checkout/hold/payment-review, notifications, developer endpoint-catalog, payments (Razorpay order/verify/webhook, refunds), customer invoices, GST register, proof review, booking reviews and moderation routes were added. The full generated list is in `docs/api/OPENAPI_REFERENCE.md`; agent D01 (`python scripts/run_45_agents.py --agent D01`) fails if this count or that file drifts from the live route table. See [Developer Control Plane](DEVELOPER_CONTROL_PLANE.md) for its additional endpoint catalog and authorization flow. Checkpoint IDs below map to `backend/tests/test_api_endpoint_checkpoints.py` and the existing marketplace, pricing, accuracy, and production-upgrade tests.

| Checkpoint | Method and endpoint | Access / behavior | Current automated checkpoint |
|---|---|---|---|
| API-01 | `GET /` | Public service identity | Pass: 200 |
| API-02 | `GET /api/v1/health` | Public liveness | Pass: 200 + request ID |
| API-03 | `GET /api/v1/ready` | Public DB readiness probe | Pass: 200 against isolated test DB |
| API-04 | `GET /api/v1/portals/directory` | Public portal directory | Pass: 200 |
| API-05 | `POST /api/v1/automation/run-cycle` | Owner only | Pass: anonymous 401 + Bearer challenge |
| API-06 | `GET /api/v1/inventory` | Public; validates range, date pair, pagination | Pass: 156 demo records, response shape, invalid-filter 422 |
| API-07 | `GET /api/v1/map/pins` | Public summary | Pass: 200 |
| API-08 | `GET /api/v1/inventory/forecast` | Public availability forecast | Pass: 200 |
| API-09 | `GET /api/v1/qr/{qr_token_or_asset_id}` | Public lookup | Pass: unknown token returns expected 404 |
| API-10 | `GET /api/v1/reviews` | Public verified-review summary | Pass: 200 |
| API-11 | `POST /api/v1/bookings/holds` | Customer scope | Pass: anonymous 401; booking service coverage in existing tests |
| API-12 | `GET /api/v1/bookings/mine` | Customer scope + tenant isolation | Pass: anonymous 401; tenant isolation in existing tests |
| API-13 | `POST /api/v1/bookings/{booking_id}/status` | Booking permission | Pass: anonymous 401; transition coverage in existing tests |
| API-14 | `GET /api/v1/campaign-orders` | `manage:enquiries` | Pass: anonymous 401 |
| API-15 | `POST /api/v1/campaign-orders` | Customer scope; durable request and idempotency key | Pass: anonymous 401; inventory and pricing regression suites |
| API-16 | `GET /api/v1/campaign-orders/mine` | Customer scope + customer filter | Pass: anonymous 401 |
| API-17 | `PATCH /api/v1/campaign-orders/{order_id}/status` | `manage:enquiries` + allowed transition | Pass: anonymous 401 |
| API-18 | `POST /api/v1/pricing/calculate` | Customer/staff/admin scope | Pass: anonymous 401; arithmetic regressions |
| API-19 | `POST /api/v1/pricing/estimate` | Customer/staff/admin scope; estimate only | Pass: anonymous 401; Decimal/GST regressions |
| API-20 | `GET /api/v1/owner/vendors/pending` | `verify:vendors` | Pass: anonymous 401 |
| API-21 | `PATCH /api/v1/owner/vendors/{user_id}/decision` | `verify:vendors` | Pass: anonymous 401 |
| API-22 | `GET /api/v1/owner/media-assets/pending` | `manage:inventory` | Pass: anonymous 401 |
| API-23 | `PATCH /api/v1/owner/media-assets/{asset_id}/decision` | `manage:inventory` | Pass: anonymous 401 |
| API-24 | `GET /api/v1/owner/dashboard` | Owner/financial-summary permission | Pass: anonymous 401 |
| API-25 | `GET /api/v1/owner/monitoring` | `owner:dashboard` | Pass: anonymous 401 |
| API-26 | `GET /api/v1/owner/area-sales` | Financial reporting permission | Pass: anonymous 401 |
| API-27 | `GET /api/v1/staff/workspace` | Staff/admin scope + permission-derived queues | Pass: anonymous 401 |
| API-28 | `POST /api/v1/uploads/presign` | Role scope + upload-purpose policy | Pass: anonymous 401 |
| API-29 | `GET /api/v1/vendor/dashboard` | Approved vendor scope | Pass: anonymous 401 |
| API-30 | `GET /api/v1/vendor/assets` | Approved vendor + linked profile | Pass: anonymous 401 |
| API-31 | `POST /api/v1/vendor/assets` | Approved vendor + linked profile | Pass: anonymous 401 |
| API-32 | `POST /api/v1/vendor/assets/{asset_id}/availability` | Vendor owns asset | Pass: anonymous 401 |
| API-33 | `POST /api/v1/vendor/bookings/{booking_code}/proof` | Vendor owns active booking + S3 check | Pass: anonymous 401 |
| API-34 | `POST /api/v1/auth/login` | Public credential endpoint | Pass: unknown valid-email account returns 401 |
| API-35 | `POST /api/v1/auth/register` | Public registration validation | Pass: invalid request returns 422; no record created |
| API-36 | `POST /api/v1/auth/otp/request` | Public, non-enumerating | Pass: unknown email returns generic 202 |
| API-37 | `POST /api/v1/auth/otp/verify` | Public verification | Pass: unknown account returns 401 |
| API-38 | `POST /api/v1/auth/refresh` | Public refresh-token exchange | Pass: missing refresh token returns 401 |
| API-39 | `POST /api/v1/auth/logout` | Public, idempotent cookie/session logout | Pass: empty logout returns 204 |

Infrastructure endpoints outside the versioned operations also have checkpoints: `GET /api/v1/openapi.json`, `GET /api/v1/docs`, `GET /docs/oauth2-redirect`, `GET /redoc`, and `GET /metrics` return 200 in development/test configuration. The new developer control-plane routes are registered and exposed in the live OpenAPI catalog; the backend suite (70 tests across six files, plus one concurrency test that runs only against PostgreSQL) covers the issue-filing workflow but not every developer write path.

## Test checkpoints and limits

Run the backend suite with `cd backend && pytest -q`. The endpoint checkpoint tests use an isolated in-memory SQLite schema; their mutating route probes omit credentials and must be rejected before a write. The broader tests exercise inventory filtering, pricing and GST arithmetic, booking state transitions, customer/vendor isolation, roles, uploads, and production service invariants.

Run frontend type checks/build with `cd frontend && npm run lint && npm run build`. UI click coverage lives in `frontend/e2e/`; it requires Playwright Chromium and a host that permits browser launch. It was blocked in this macOS sandbox when Chromium/Chrome terminated at launch, so endpoint checkpoints do not claim that browser E2E has passed.

Business-path caveats remain: proof upload requires configured AWS/S3; staff queues report shared counts rather than assigned tasks; vendor payout ledgers are not modelled, so payout figures stay empty; online card/UPI payment needs Razorpay keys. Bookings, payments, GST tax invoices, credit notes, refunds and webhook events are persisted (see *Payments, invoices and refunds* below). Remaining limits are documented in `docs/audits/DASHBOARD_DATA_AUDIT.md` and `docs/audits/PRODUCTION_ARCHITECTURE_AUDIT.md`.


## QR, availability, enquiry, and booking request flow

### Manual sales enquiry attribution

```mermaid
sequenceDiagram
    participant Staff as Staff / Owner portal
    participant Proxy as Same-origin API proxy
    participant API as POST /api/v1/enquiries/manual
    participant DB as enquiries + users
    participant Inbox as Owner / Sales notifications
    Staff->>Proxy: Contact, company, optional placement, notes
    Proxy->>API: Forward session-authenticated request
    API->>API: Check manage:enquiries and active staff account
    API->>DB: Save source=staff_manual, created_by_user_id, created_by_role
    API->>Inbox: Notify owner and sales manager
    API-->>Staff: Enquiry code and creator attribution
```

`POST /api/v1/enquiries/manual` accepts the same validated contact fields as public enquiry intake and requires the `manage:enquiries` permission. The API derives the creator identity and role from the authenticated session; clients cannot assign attribution fields. Owner enquiry records display public vs manually entered leads and the attributed employee.

```mermaid
sequenceDiagram
  actor Visitor
  participant QR as Public QR scan page
  participant API as GET /api/v1/qr/{asset_code}
  participant Enquiry as POST /api/v1/enquiries
  participant Owner as Owner enquiry/order queues
  participant Customer as Authenticated estimate tool
  Visitor->>QR: Scan placement code
  QR->>API: Resolve listing and current booking status
  API-->>QR: Listing, indicative rate, current occupied-through date
  Visitor->>Enquiry: Submit availability enquiry and contact details
  Enquiry-->>Owner: Persist ENQ record for sales follow-up
  Visitor->>Customer: Sign in to continue with selected placement
  Customer->>Owner: Submit dated campaign order with server estimate
  Note over Customer,Owner: Request enters owner queue; no payment or reservation is implied
```

`GET /api/v1/map/status` summarizes listed, available-now, currently-booked, upcoming-booking, and expired permit/certificate counts. Vendor dashboards derive their own available/sold-out/upcoming/expired counts from their persisted inventory records. `GET /api/v1/owner/enquiries` and `GET /api/v1/campaign-orders` supply owner sales queues. Public enquiries are persisted by migration `007_public_enquiries` with contact, placement, optional dates, and indicative estimate snapshot.

QR pages link to the existing customer estimate flow and preselect the scanned asset after sign-in. That flow can submit a durable campaign request with a priced total. It does not charge a card, issue a tax invoice, or reserve inventory; those actions require a configured payment provider and transactional booking/ledger workflow.


## Payments, invoices and refunds (durable ledger)

Every payment path writes the same database records through `app/services/ledger_service.py`, inside one transaction:
a verified `payments` row per booking (idempotency key `<order>:<booking>`), the booking moved to `Confirmed` with a
`booking_status_history` row, and one GST tax invoice per payment (`invoices.payment_id` is unique). Invoice and credit-note
numbers come from `document_sequences` under a row lock, so they are unique and gap-free across API replicas, restart with
each Indian financial year (1 April), and fit GST Rule 46's 16 characters (`DA/2627/INV00001`, `DA/2627/CRN00001`).
The place of supply is the state code in the customer's GSTIN; unregistered customers are taxed in the supplier state
(`COMPANY_STATE_CODE`), giving CGST+SGST intra-state and IGST inter-state.

### Offline payment: `POST /campaign-orders/{id}/checkout` → `PATCH /campaign-orders/{id}/payment-review`

Finance verifies cash or a bank reference. Verification is refused if any media hold lapsed (the dates may be sold).
On success the ledger above is written and the customer is notified with the invoice numbers.

### Online payment: `POST /payments/razorpay/orders` → Razorpay Checkout → `POST /payments/razorpay/verify` and/or the webhook

```mermaid
sequenceDiagram
  actor Customer
  participant UI as Customer order card
  participant API as FastAPI payments router
  participant RZP as Razorpay
  participant DB as payments · invoices · webhook_events
  Customer->>UI: Pay online (active hold)
  UI->>API: POST /payments/razorpay/orders
  API->>RZP: orders.create(amount in paise, receipt = order id)
  API-->>UI: razorpay_order_id, key id (bookings → Payment Pending, hold extended to ONLINE_PAYMENT_HOLD_MINUTES)
  UI->>RZP: Checkout (card / UPI / netbanking)
  RZP-->>UI: payment id + HMAC(order|payment, key secret)
  UI->>API: POST /payments/razorpay/verify
  API->>DB: settle once (ledger) → invoices
  RZP->>API: POST /payments/razorpay/webhook (X-Razorpay-Signature, X-Razorpay-Event-Id)
  API->>API: HMAC-SHA256 over the raw body, constant-time compare
  API->>DB: INSERT webhook_events(event_id UNIQUE) — a replay or concurrent duplicate returns "duplicate"
  API->>DB: already settled → no-op; captured amount must equal the quote in paise
```

The browser callback and the webhook converge on one settlement function, so whichever arrives first settles and the
other is a no-op. A capture that arrives after the hold lapsed **and** the dates were re-sold is recorded as money received
but not confirmed: the order goes to finance review and must be refunded. A second capture for an already-paid order is
flagged to finance as a duplicate payment.

### Refunds and credit notes: `POST /payments/refunds` → `PATCH /payments/refunds/{id}` (or `refund.processed` webhook)

Finance (`manage:refunds`) refunds up to the verified, not-yet-refunded balance, split across the order's payments in
proportion to what is refundable. Bookings move to `Refund Pending` when `cancel_bookings` is true, stay running when it is false (goodwill credit), and by default only when the refund returns the whole refundable balance. Razorpay-paid orders
are refunded through the Razorpay API and complete on the `refund.processed` webhook; offline refunds are marked processed
with the bank reference. Processing issues a credit note number and moves the booking to `Refunded`; a fully refunded
order becomes `CANCELLED`. Cancellation fee schedules are a business policy and are entered as the refund amount.

### Reporting

`GET /customer/invoices[/{id}]` returns the customer's own invoices (printable view at `/customer-portal/invoices/{id}`).
`GET /owner/gst-register.csv?from_date&to_date` (`manage:invoices`) exports tax invoices and credit notes (negative rows)
with GSTIN, place of supply, SAC 998366 and the CGST/SGST/IGST split for GSTR-1 preparation. The owner dashboard's
collected revenue, receivables and invoice GST (including IGST) now come from these records.

### Booking lifecycle and holds

`POST /bookings/{booking_code}/status` changes persisted bookings only, along the allowed transition graph, and records
history; it may set `In Execution`, `Completed` or `Cancelled` — confirmation and refunds come only from the payment and
refund flows. The worker (`app/workers/worker.py`, every 30 s; also `POST /automation/run-cycle` for the owner) cancels
lapsed holds in both `Awaiting Approval` and `Payment Pending`, moves `Confirmed` bookings to `In Execution` on the start
date and to `Completed` after the end date, and sends T-7/T-1 renewal reminders once each (keyed in
`message_delivery_logs`). Pricing, campaign requests and holds resolve live database listings first
(`app/services/live_inventory.py`); seed fixtures are only a fallback and can never be held or paid.

### Reviews and proof of display

Customers review their own `Completed` bookings once (`POST /bookings/{code}/review`); reviews publish to `GET /reviews`
immediately. Vendors reply once (`PATCH /vendor/reviews/{id}/reply`); staff with `moderate:reviews` hide or republish
with a recorded reason (`PATCH /owner/reviews/{id}`). Staff with `verify:execution` approve or reject proof-of-display
uploads (`GET /owner/proofs`, `PATCH /owner/proofs/{id}/decision`); approval marks the execution `Admin Verified`.
