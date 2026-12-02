# Developer Control Plane

## Access and boundaries

The control plane is a separate dark-theme interface at `/developer-portal`. Next middleware requires a valid access token in staff/admin scope; the page also checks the developer API role. The owner can enter for oversight. The API independently enforces authorization, so hiding the UI never grants access.

The developer role can create staff/customer/vendor accounts and grant or revoke the existing built-in roles. It cannot grant, revoke, or edit the owner/developer roles, cannot change its own roles, and cannot edit the server permission matrix. Permissions stay checked into `backend/app/core/security.py`; editing role permissions in a database UI without changing authorization enforcement would be unsafe.

## Endpoint flows

```mermaid
flowchart LR
  Staff[Developer / owner] --> Page[Next.js /developer-portal]
  Page --> Proxy[/api/backend/* same-origin proxy]
  Proxy --> API[FastAPI /api/v1/developer/*]
  API --> Guard[Active DB session + developer/owner role]
  Guard --> Accounts[Users, roles, audit log]
  Guard --> Banners[Sales banners]
  Guard --> Issues[Developer issue queue]
  Guard --> Trace[Recent request trace ring]
  Guard --> Runtime[Health, CPU/RSS, HTTP metrics]
  Guard --> Failures[Background task failure records]
  Banners --> Owner[GET /api/v1/owner/sales-banners]
  Owner --> OwnerUI[Owner dashboard · Sales banners tab]
```

### Add and change roles

`POST /api/v1/developer/users` hashes the supplied initial password, stores a user with phone number, assigns a built-in role, and records an audit entry. `PUT /api/v1/developer/users/{user_id}/roles` grants or revokes that user's role and records an audit entry. Developers cannot alter their own access; owner and developer role changes remain reserved for the owner administrator.

### Publish a sales banner

`POST /api/v1/developer/banners` creates a Draft, Active, or Paused banner with a required title, image URL, location, and display surface. `PATCH /api/v1/developer/banners/{banner_id}` updates it; `DELETE` archives it. `GET /api/v1/owner/sales-banners` gives the owner the shared register, including location and status. A sales banner is campaign creative metadata; it is not a booked media placement or recorded revenue.

### Trace an issue

Authenticated users submit `POST /api/v1/developer/issues` with a description, affected URL, severity, and optional `X-Request-ID`. Developers use `GET /api/v1/developer/issues` and `PATCH /api/v1/developer/issues/{issue_id}` to triage and resolve it. Request traces are correlated with the `request_id` response header and `GET /api/v1/developer/logs`.

## Endpoint reference

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/banners/active?placement=homepage` | Read active, date-valid public campaign creative for homepage/marketplace surfaces |
| GET | `/api/v1/developer/overview` | Health/readiness, DB latency, request metrics, process CPU sample, peak RSS, host load, open queue counts |
| GET | `/api/v1/developer/users` | Search/list active user records and assigned roles |
| POST | `/api/v1/developer/users` | Create account and assign one existing built-in role |
| GET | `/api/v1/developer/roles` | List server-defined roles and their checked-in permissions |
| PUT | `/api/v1/developer/users/{id}/roles` | Grant or revoke a built-in role |
| GET | `/api/v1/developer/logs` | Bounded recent request summaries, newest first |
| GET | `/api/v1/developer/failures` | Background task failures and resolution state |
| POST | `/api/v1/developer/issues` | File an issue (any authenticated account) |
| GET/PATCH | `/api/v1/developer/issues[/{id}]` | Developer issue queue and status updates |
| GET/POST | `/api/v1/developer/banners` | Browse/create location-tagged campaign banners |
| PATCH/DELETE | `/api/v1/developer/banners/{id}` | Update or archive a banner |
| GET | `/api/v1/owner/sales-banners` | Read shared sales banner register in owner dashboard |

## Observability scope

Request logs contain method, URL path without query string, status, duration, timestamp, and request ID. They do not contain request bodies, query parameters, credentials, or authorization headers. The in-memory trace buffer holds at most 1,000 events and is cleared at process restart. HTTP metrics, CPU sample, and host load are also per-process or host-local; they are not historical or aggregated across workers. `max_rss_mb` is the process peak resident memory reported by the operating system. Use a centralized metrics/logging service for production history and multi-instance aggregation.

The `BackgroundTaskFailure` panel reads persisted worker failure records. It does not invent job state when the worker queue is unconfigured. Sales banner image URLs must be reachable from user browsers; active campaigns render on the homepage and marketplace, while the owner dashboard shows the management register; production should prefer a controlled CDN/object-storage domain. An account created here is assigned an initial password directly; distribute it only through an approved secure channel and require credential rotation through the organization's identity process.
