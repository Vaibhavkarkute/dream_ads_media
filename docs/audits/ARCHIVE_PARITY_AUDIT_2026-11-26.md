# Source archive parity audit

**Compared:** `dreamsadverstings_fullstack_source (8).zip` against the current `outputs/dreamsadverstings` application.

## Result

The archive is an earlier snapshot of this application. Its five `frontend/public/*.html` files are large, duplicated, single-page prototypes. The embedded JavaScript keeps bookings, payments, portal sessions, reviews, and dashboard actions in browser memory or local storage. Its inventory data is the same 156-row Pune demo seed already used by the current project. Those pages are not a reliable source for production transactions or financial totals.

The current application has replaced that prototype with Next.js routes, API-backed forms, authenticated portal routes, server-side role checks, and persistent database records for account and request workflows. Importing the old HTML or its `.env` would reintroduce stale UI behavior and local demo state. The archive `.env` was not read or copied.

## Feature comparison

| Archive capability | Current implementation | Status |
|---|---|---|
| Public home, services, inventory, map, portfolio, case studies, clients, planner, QR, reviews, contact | Next.js homepage sections with matching anchors; marketplace filters, API-backed map/status, QR status page, enquiry form, review summary | Implemented; public map uses a schematic coordinate view rather than a street-tile map |
| Compare, shortlist, ask about availability, campaign estimate | Inventory cards, campaign request drawer, browser shortlist, server-priced estimate and persisted campaign-order request | Implemented; estimates and requests are not confirmed bookings |
| Customer requests and bookings | Tenant-scoped customer portal reads persisted campaign orders and booking records | Implemented for available records |
| Customer payments, tax invoices, proof, quote acceptance/rejection | Archive actions use sample/browser state; current customer UI clearly reports that verified payment/invoice/proof records are not yet connected to the campaign request flow | Intentionally not represented as live until durable transaction endpoints exist |
| Vendor listing, availability, proof upload | Authenticated vendor routes, approval queue, availability and configured private object-storage upload | Implemented with owner approval and storage configuration gates |
| Owner sales, enquiries, staff, inventory review, banners, monitoring | Owner and developer dashboards backed by API records; demo inventory and indicative requests are labeled separately | Implemented where source records exist; missing finance inputs remain explicit |
| Sample sales, invoice, review, staff and campaign data embedded in the HTML | Not promoted into the live database or dashboards | Correctly excluded as unverified demo data |

## Remaining implementation boundary

The current campaign request is a lead, not a booking or payment. Production customer payment and invoice views require durable booking/payment records, verified payment-provider webhook events, and immutable invoice allocation. The archive does not supply those records or a trustworthy transaction implementation, so its sample figures and browser-only payment actions cannot be ported as real functionality.

The complete route and operational limitations are documented in `PRODUCTION_ARCHITECTURE_AUDIT.md` and `DASHBOARD_DATA_AUDIT.md`.
