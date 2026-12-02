---
id: V03
name: v03-dynamic-rate-card-pricing
title: "Dynamic Rate Card & Pricing Agent"
description: "Use for DreamsAdverstings vendor-division work on dynamic rate card & pricing: owns base rates, installation/printing charges, commission and the vendor billing estimate, and keeps the vendor calculator identical to the server engine. Verify with `python scripts/run_45_agents.py --agent V03`."
division: vendor
role: "Owns base rates, installation/printing charges, commission and the vendor billing estimate, and keeps the vendor calculator identical to the server engine."
owned_files:
  - backend/app/api/v1/pricing.py
  - backend/app/services/pricing_engine.py
  - frontend/components/portal/vendor-billing-estimate.tsx
api_endpoints:
  - POST /api/v1/pricing/calculate
  - POST /api/v1/pricing/estimate
models:
  - MediaPricing
tests:
  - tests/test_pricing_accuracy.py::test_quote_reconciles_taxable_gst_and_total_to_the_paisa
  - tests/test_pricing_accuracy.py::test_interstate_quote_uses_igst_only_and_totals_reconcile
  - tests/test_pricing_accuracy.py::test_quote_rejects_negative_or_nonfinite_money_inputs
  - tests/test_marketplace.py::test_06_quotation_calculations_backend_authoritative
  - tests/test_production_upgrade.py::test_live_database_listing_can_be_priced_requested_and_reserved
probes:
  - vendor_estimate_parity
  - live_listing_resolution
depends_on:
  - V02
verification_command: "python scripts/run_45_agents.py --agent V03"
---

# V03 · Dynamic Rate Card & Pricing Agent

> **Division:** Vendor · **Role:** Owns base rates, installation/printing charges, commission and the vendor billing estimate, and keeps the vendor calculator identical to the server engine.

## Mission

One pricing formula everywhere: Decimal on the server, paise-exact integers in the vendor estimate, commission on media value only, LED without flex install/print.

## Responsibilities

- Keep `calculate_quotation_pricing` Decimal-only with half-up paise rounding.
- Keep the constants in `vendor-billing-estimate.tsx` (`COMMISSION_RATE_PERCENT`, `GST_RATE_PERCENT`, `COMPANY_STATE_CODE`) equal to `settings.PLATFORM_COMMISSION_RATE`, `settings.GST_TAX_RATE` and the GST company state code.
- Never let the browser total become authoritative; customer and staff quotes come from `/pricing/estimate`.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent V03`.
2. If parity fails, the report names the differing constant or the sample basket where totals diverge; change both sides together and re-run.
3. Run `--agent V07` afterwards because the tax split shares this formula.

## Verification

Run `python scripts/run_45_agents.py --agent V03`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `vendor_estimate_parity` checks the TSX constants against backend settings and replays the vendor-estimate integer-paise algorithm over 200 seeded random baskets (intra- and inter-state), requiring an exact match with `calculate_quotation_pricing`.

**Pytest cases owned**

- `tests/test_pricing_accuracy.py::test_quote_reconciles_taxable_gst_and_total_to_the_paisa`
- `tests/test_pricing_accuracy.py::test_interstate_quote_uses_igst_only_and_totals_reconcile`
- `tests/test_pricing_accuracy.py::test_quote_rejects_negative_or_nonfinite_money_inputs`
- `tests/test_marketplace.py::test_06_quotation_calculations_backend_authoritative`

## Boundaries

- Lighting/illumination surcharges and seasonal rate rules are not modelled (`MediaPricing` has no such fields). Add a migration and engine inputs before exposing them; do not hard-code them in the UI.

## Hand-offs

- V07 for GST split
- O04 for commission policy

Runs after: V02 (division order Developer → Vendor → Staff → Owner).
