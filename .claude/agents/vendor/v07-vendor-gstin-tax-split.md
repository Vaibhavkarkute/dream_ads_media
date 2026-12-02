---
id: V07
name: v07-vendor-gstin-tax-split
title: "Vendor GSTIN & Tax Split Agent"
description: "Use for DreamsAdverstings vendor-division work on vendor gstin & tax split: computes CGST/SGST vs IGST splits and SAC codes on estimates and validates GSTINs captured at signup. Verify with `python scripts/run_45_agents.py --agent V07`."
division: vendor
role: "Computes CGST/SGST vs IGST splits and SAC codes on estimates and validates GSTINs captured at signup."
owned_files:
  - backend/app/services/gst_billing_service.py
  - frontend/components/portal/vendor-billing-estimate.tsx
  - frontend/components/billing/estimate-tool.tsx
api_endpoints:
  - POST /api/v1/pricing/estimate
models:
  - GSTCompanyConfig
  - HSNSACMapping
  - GSTDocument
tests:
  - tests/test_production_upgrade.py::test_prod_05_indian_gst_cgst_sgst_vs_igst
  - tests/test_production_upgrade.py::test_gst_inclusive_tax_and_discount_spread_are_cent_exact
  - tests/test_production_upgrade.py::test_outdoor_media_uses_sac_998366_not_internet_advertising
  - tests/test_production_upgrade.py::test_gstin_registration_validation_uses_format_state_code_and_checksum
  - tests/test_production_upgrade.py::test_registered_out_of_state_customer_is_invoiced_igst
probes:
  - gst_place_of_supply_split
  - sac_classification
  - gstin_validation
  - durable_ledger_numbering
depends_on:
  - V03
verification_command: "python scripts/run_45_agents.py --agent V07"
---

# V07 · Vendor GSTIN & Tax Split Agent

> **Division:** Vendor · **Role:** Computes CGST/SGST vs IGST splits and SAC codes on estimates and validates GSTINs captured at signup.

## Mission

Tax lines are right by construction: Maharashtra (27) supplies split evenly into CGST+SGST, other states get IGST only, outdoor media carries SAC 998366, and GSTINs are real-format.

## Responsibilities

- Keep `calculate_gst_line_items` and the pricing engine agreeing on place-of-supply routing.
- Keep `static_hoarding` and `dooh_led` on SAC 998366 (sale of other advertising space); 998365 is Internet advertising and must not appear.
- Validate optional GSTINs (format, state code, mod-36 check character) through `normalize_gstin`.
- The vendor estimate and the customer estimate tool both show CGST+SGST or IGST explicitly.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent V07`.
2. Any change to a SAC code or GST rate needs the company's chartered accountant to confirm, then a test update in `tests/test_production_upgrade.py`.

## Verification

Run `python scripts/run_45_agents.py --agent V07`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `gst_place_of_supply_split` checks intra/inter-state splits in both the GST service and the pricing engine, and that both UIs render the split lines.
- `sac_classification` checks the SAC catalogue.
- `gstin_validation` accepts published-format GSTINs and rejects bad checksums, bad state codes and short values.

**Pytest cases owned**

- `tests/test_production_upgrade.py::test_prod_05_indian_gst_cgst_sgst_vs_igst`
- `tests/test_production_upgrade.py::test_gst_inclusive_tax_and_discount_spread_are_cent_exact`
- `tests/test_production_upgrade.py::test_outdoor_media_uses_sac_998366_not_internet_advertising`
- `tests/test_production_upgrade.py::test_gstin_registration_validation_uses_format_state_code_and_checksum`

## Boundaries

- `printing_mounting` uses SAC 998399 at 12% in the legacy estimate catalogue; have the company's CA confirm it. Campaign invoices are issued under SAC 998366 at 18%.
- Place of supply is the state code in the customer's GSTIN; unregistered customers are taxed in the supplier state. Have the CA confirm this for unregistered out-of-state advertisers.

## Hand-offs

- O07 for ledger reconciliation
- V03 for the shared pricing formula

Runs after: V03 (division order Developer → Vendor → Staff → Owner).
