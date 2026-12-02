---
id: O07
name: o07-master-gst-gstr-auditor
title: "Master GST & GSTR Auditor Agent"
description: "Use for DreamsAdverstings owner-division work on master gst & gstr auditor: reconciles platform CGST/SGST/IGST ledgers, SAC codes and document numbering. Verify with `python scripts/run_45_agents.py --agent O07`."
division: owner
role: "Reconciles platform CGST/SGST/IGST ledgers, SAC codes and document numbering."
owned_files:
  - backend/app/services/gst_billing_service.py
  - backend/app/services/analytics_and_expiry_service.py
api_endpoints:
  - GET /api/v1/owner/dashboard
  - GET /api/v1/owner/gst-register.csv
models:
  - GSTDocument
  - Invoice
  - HSNSACMapping
  - DocumentSequence
  - Refund
tests:
  - tests/test_production_upgrade.py::test_prod_06_atomic_fy_invoice_and_immutability
  - tests/test_production_upgrade.py::test_gst_inclusive_tax_and_discount_spread_are_cent_exact
  - tests/test_production_upgrade.py::test_offline_verification_writes_payments_invoices_and_owner_revenue
  - tests/test_production_upgrade.py::test_registered_out_of_state_customer_is_invoiced_igst
  - tests/test_production_upgrade.py::test_partial_refund_issues_credit_note_and_reduces_collected_revenue
  - tests/test_production_upgrade.py::test_document_numbers_are_sequential_per_financial_year
probes:
  - gst_document_sequence
  - gst_ledger_reconciliation
  - sac_classification
  - durable_ledger_numbering
depends_on:
  - V07
  - S10
verification_command: "python scripts/run_45_agents.py --agent O07"
---

# O07 · Master GST & GSTR Auditor Agent

> **Division:** Owner · **Role:** Reconciles platform CGST/SGST/IGST ledgers, SAC codes and document numbering.

## Mission

Every rupee of tax reconciles line by line, and the numbering and SAC catalogue are fit for GSTR filing.

## Responsibilities

- Line taxes sum to document totals for any basket, intra and inter-state.
- Document numbers are unique per type and financial year.

## Operating procedure

1. Run `python scripts/run_45_agents.py --agent O07`.

## Verification

Run `python scripts/run_45_agents.py --agent O07`. The orchestrator executes these checks against the real code:

**Generic (from this file's frontmatter)**

- `definition`: frontmatter complete, ID/division/file name consistent, probes and dependencies known.
- `owned_files`: every owned path exists (globs must match at least one file).
- `python_compile`: owned Python files compile.
- `api_endpoints`: every declared `METHOD /path` is registered on the live FastAPI app.
- `models`: every declared SQLAlchemy model is mapped.
- `frontend_calls`: every `/api/backend/*` or API-client call in owned `.ts/.tsx` files resolves to a live route with the same HTTP method.
- `tests`: every declared pytest case exists and passes.

**Agent-specific probes**

- `gst_ledger_reconciliation` generates 300 random baskets and requires CGST+SGST+IGST to equal total tax and taxable+tax to equal grand total to the paisa.

**Pytest cases owned**

- `tests/test_production_upgrade.py::test_prod_06_atomic_fy_invoice_and_immutability`
- `tests/test_production_upgrade.py::test_gst_inclusive_tax_and_discount_spread_are_cent_exact`

## Boundaries

- The GST register CSV covers tax invoices and credit notes for GSTR-1 preparation; GSTR-3B summaries and e-invoicing (IRN/QR) are not generated.

## Hand-offs

- V07 for codes
- S10 for documents

Runs after: V07, S10 (division order Developer → Vendor → Staff → Owner).
