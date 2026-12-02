# Dashboard and Data Audit

## Findings before the dashboard changes

1. **Owner revenue was synthetic.** `ProductionAnalyticsAndExpiryService` assigned booked/expiring status by inventory sequence number, used a fixed reference date, treated each asset's monthly asking rate as booked revenue, and multiplied it for week/quarter/year totals. It did not read booking or payment records.
2. **The owner route was not a sales dashboard.** `/owner/dashboard` returned a daily digest from process-local booking/payment dictionaries. The owner page displayed only health and HTTP metrics, so it did not show that digest or persistent database transactions.
3. **Operational transactions are not durable.** Booking holds and payment ledgers are stored in the in-process `MarketplacePlatformKernel`. They reset on API restart and are not the SQLAlchemy `Booking` and `Payment` rows. Campaign-order requests are persisted, but are leads and must not be counted as sales.
4. **Staff finance inputs do not exist.** Staff identities/roles are stored as regular users, while `StaffManagementService` keeps its own directory only in memory. There is no persisted target, salary, commission-tier, payroll, reimbursement, or salesperson assignment record. `Quotation.prepared_by_id` is available for future attribution but quote creation is not implemented in the API.
5. **Vendor finance inputs are incomplete.** `VendorProfile` stores business/KYC fields and commission rate, but no payout ledger or settlement state exists. The public 156 inventory rows are fixture records with a demo vendor label and are not tied to a persisted vendor profile.
6. **The vendor UI was a generic placeholder.** `/vendor-portal` rendered `PortalHome`, which showed links rather than vendor-owned inventory, active bookings, compliance state, or settlements.
7. **Legacy HTML metrics are sample UI state.** Its 156 `INITIAL_INVENTORY` entries exactly match `backend/app/seed_data.json`. The embedded staff directory has five example names/roles but no targets or pay data. Its transaction snippets include test-mode payment references, demo customers, and sample invoices/case studies. They are not a transaction ledger and were not promoted to production financial records.
8. **The supplied folder contains local-only material.** The uploaded project includes `.env`, build outputs and dependency folders. Those are excluded from the workspace merge/archive; secrets are not imported. The working project already contains the supplied source tree plus the previous image/build fixes.

## Changes in this update

- Owner dashboard API now aggregates persisted bookings, verified payments, refunds, invoices, campaign requests, vendor profiles, and staff attribution from SQLAlchemy records. Requests remain separately labeled as indicative pipeline.
- A separate process-local transaction snapshot reads current booking/payment/GST services and is explicitly marked volatile. New booking holds retain the quote's taxable, GST and grand-total amounts for exact later calculation.
- Staff sales count only cash received for confirmed, in-execution, or completed bookings and allocate pre-GST value using the saved quote totals. Cancelled, unpaid, and pending bookings do not create realized sales. Missing target, commission, and payroll configuration is shown as missing rather than fabricated.
- Vendor dashboard reads only the authenticated vendor's persisted profile, inventory, bookings, and verified receipts. Payout amounts remain unavailable until a payout ledger exists.
- Map and forecast states now derive from actual active booking dates and inventory availability dates. Future/unconfirmed dates are shown as date-check items; seed sequence numbers no longer create fake bookings.

## Remaining source-data requirements

To populate real staff targets/payroll and vendor settlements, the business must provide approved records and payout rules. The legacy HTML does not contain reliable values for these fields. Booking, payment and GST runtime adapters also need durable persistence before process-local metrics can be treated as an auditable production ledger.

## Accuracy audit and fixes from the local verification pass

| File / function | Finding | Fix |
|---|---|---|
| `backend/app/services/pricing_engine.py:calculate_quotation_pricing` | Rate defaults and service charges were routed through floats; invalid negative/non-finite values were not rejected; every estimate split GST into CGST/SGST. | Decimal-only intermediates and validation; explicit place-of-supply state handling emits IGST for interstate estimates and reconciles gross to taxable plus tax. |
| `backend/app/api/v1/pricing.py:_build_pricing` | Request schema could not express place of supply, multiplied inventory rates in binary float, and estimate rows always listed CGST/SGST. | Decimal services input and rate multiplication; validated two-digit state code and matching tax line breakdown. |
| `backend/app/services/booking_engine.py:place_booking_hold` | Stored booking payable was rounded from a float. | Normalize through Decimal half-up paise rounding and retain Decimal in the runtime booking. |
| `frontend/lib/api-client.ts` / `frontend/components/billing/estimate-tool.tsx` | Pricing response contract and estimate presentation had no interstate tax fields. | Added state/supply/tax fields and show the correct CGST+SGST or IGST breakdown. |
| `backend/tests/test_pricing_accuracy.py` | No regression coverage for quote paise reconciliation or interstate pricing. | Added exact arithmetic, IGST-only, total reconciliation, and invalid amount checks. |
| `backend/migrations/versions` vs `backend/app/models/entities.py` | Schema parity had not been verified against a clean database. | Ran Alembic upgrade head then `alembic check` on a temporary SQLite database; no pending upgrade operations detected. |

Other audited gaps remain as listed above: persisted staff finance/payroll and vendor payout sources do not exist, operational booking/payment ledgers are process-local, and the seed command intentionally seeds only RBAC. These cannot be filled with accurate amounts without source data and durable ledger models.

## Route and local runtime verification

- Confirmed routes: `GET /api/v1/health`, `GET /api/v1/ready`, development docs at `/api/v1/docs`, public `GET /api/v1/inventory`, authenticated owner dashboard at `/api/v1/owner/dashboard`, authenticated vendor dashboard at `/api/v1/vendor/dashboard`, and owner area sales at `/api/v1/owner/area-sales`.
- The requested aliases `/health`, `/docs`, `/api/vendors`, `/api/staff/finance`, and `/api/owner/analytics` are not implemented. The actual API uses `/api/v1/...`; there is no staff-finance endpoint. Unauthenticated owner/vendor dashboards correctly return 401.
- Local PostgreSQL/Redis were not started because Docker Desktop's daemon is unavailable. Local development used a migrated, RBAC-seeded SQLite file under `/private/tmp`; the frontend/API proxy and inventory endpoints responded successfully.
- The browser portal routes require signed-in users. No demo owner/vendor/customer accounts are provisioned by the seed script, so the portals redirect to sign-in until valid accounts are created through the supported account flow. No credentials were invented for this run.
- The working tree contains no standalone portal HTML pages; these portals are implemented as Next.js routes. Legacy HTML transaction snippets were treated as unverified examples, per the findings above.

## Portal and image hardening update

- Fixed Tailwind's content scan to include the component and shared data/type directories. The generated production stylesheet had omitted classes used by marketplace cards, collapsing the image region even though the local JPEG files loaded. Confirmed in the local browser that cards now display the Pune illustrative photos with location, campaign selection, size, and rate content.
- Replaced the generic customer portal with a tenant-scoped campaign workspace for live enquiries and bookings, with dedicated sections for approvals, holds, payments/invoices, saved media, and support. Empty financial/notification states are not filled with the example figures from the supplied brief.
- Replaced the generic vendor page with authenticated inventory submission, review status, availability windows, booking execution, and proof upload flows. Proof uploads require configured private S3 storage; payout figures remain absent until a payout ledger exists.
- Added the authenticated staff workspace endpoint and portal, with role/permission display and shared operational queue counts. Personal task assignments and payroll remain unmodeled.
- Added owner review actions for non-demo vendor submissions. Approved database inventory is included in public discovery; demo fixture inventory remains marked separately.
- Added private S3 CORS configuration through an explicit Terraform origin variable so the browser upload flow can PUT files only to the configured bucket.
- Local smoke checks returned HTTP 200 for `/api/v1/health` and `/api/v1/inventory`; OpenAPI confirms vendor submission/availability/proof, staff workspace, and owner asset-review routes. Portal pages remain protected by sign-in.

## Portal action and destination audit

- Removed staff queue cards' same-section `#queues` links. They reported a navigation action without opening work; they now describe the shared queue count and the missing personal task view.
- Added `/owner-admin-portal/monitoring` for the existing system health dashboard, linked it from the owner workspace, and added owner sign-out and a return-to-dashboard link.
- Added Playwright regression coverage for customer tabs and estimate navigation, vendor asset/availability submission, staff refresh, owner asset approval, dashboard period selection, CSV export, monitoring navigation, and portal sign-out.
- Local static route checks returned HTTP 200 for all four signed-in portal pages. Internal links rendered in their initial views resolved to valid destinations.
- The Playwright run could not execute the interactions in this macOS sandbox: Chromium and the installed Google Chrome process terminated during browser launch. The test file type-checks, and the production build passes; rerun `npm run test:e2e` on a host where Playwright can launch Chromium to verify the click-level scenarios.
