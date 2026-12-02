---
id: V10
name: v10-vendor-renewal-alert-dispatcher
title: "Vendor Renewal & Alert Dispatcher Agent"
description: "Use for DreamsAdverstings vendor-division work on vendor renewal & alert dispatcher: sends renewal prompts, booking alerts and notification inbox updates to the right accounts. Verify with `python scripts/run_45_agents.py --agent V10`."
division: vendor
role: "Sends renewal prompts, booking alerts and notification inbox updates to the right accounts."
owned_files:
  - backend/app/services/messaging_service.py
  - backend/app/services/notifications.py
  - frontend/components/portal/notification-inbox.tsx
api_endpoints:
  - GET /api/v1/notifications/mine
  - PATCH /api/v1/notifications/mine/{notification_id}/read
models:
  - Notification
  - MessageDeliveryLog
tests:
  - tests/test_production_upgrade.py::test_booking_status_route_uses_database_bookings_and_lifecycle_worker
probes:
  - notification_fanout
  - whatsapp_webhook_signature
depends_on:
  - D07
verification_command: "python scripts/run_45_agents.py --agent V10"
---

# V10 · Vendor Renewal & Alert Dispatcher Agent

> **Division:** Vendor · **Role:** Sends renewal prompts, booking alerts and notification inbox updates to the right accounts.

## Mission

Every alert lands in exactly the intended inboxes and can be marked read only by its recipient.

## Responsibilities

- `notify_roles` fans out to active holders of the named roles; `notify_user` targets one account.
- `/notifications/mine` returns only the caller's notifications; marking another user's item read must 404.
- WhatsApp webhook signatures are verified with the app secret before processing.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent V10`.

## Verification

Run `python scripts/run_45_agents.py --agent V10`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `notification_fanout` creates two role holders and an outsider, fans out, checks inbox isolation over HTTP and that a user cannot mark someone else's notification read.
- `whatsapp_webhook_signature` signs a payload with the configured secret and requires valid/invalid outcomes.

## Boundaries

- Renewal reminders are durable in-app notifications sent once each at T-7 and T-1 (keyed in `message_delivery_logs`). WhatsApp and email delivery need provider credentials.

## Hand-offs

- D07 for queue durability
- O11 for owner digests

Runs after: D07 (division order Developer → Vendor → Staff → Owner).
