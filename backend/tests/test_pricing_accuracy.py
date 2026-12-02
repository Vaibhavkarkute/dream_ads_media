from decimal import Decimal

from app.services.pricing_engine import calculate_quotation_pricing


def test_quote_reconciles_taxable_gst_and_total_to_the_paisa():
    quote = calculate_quotation_pricing(
        [{"id": "asset-1", "display_cost_pm": "0.10", "duration_months": 3,
          "area_sqft": "0", "installation_cost": "0", "printing_cost": "0"}],
        additional_services_inr="0.10",
    )
    assert quote["subtotal_display"] == 0.3
    assert quote["taxable_amount"] == 0.42  # 0.30 + 0.10 services + rounded 8% commission
    assert quote["gst_amount"] == 0.08
    assert quote["cgst_amount"] + quote["sgst_amount"] == quote["gst_amount"]
    assert Decimal(str(quote["grand_total"])) == Decimal(str(quote["taxable_amount"])) + Decimal(str(quote["gst_amount"]))


def test_interstate_quote_uses_igst_only_and_totals_reconcile():
    quote = calculate_quotation_pricing(
        [{"id": "asset-1", "display_cost_pm": "100000.01", "area_sqft": "0",
          "installation_cost": "0", "printing_cost": "0"}],
        place_of_supply_state_code="29",
    )
    assert quote["supply_type"] == "Inter-State (IGST)"
    assert quote["cgst_amount"] == quote["sgst_amount"] == 0
    assert quote["igst_amount"] == quote["gst_amount"]
    assert Decimal(str(quote["grand_total"])) == Decimal(str(quote["taxable_amount"])) + Decimal(str(quote["igst_amount"]))


def test_quote_rejects_negative_or_nonfinite_money_inputs():
    for value in ("-0.01", "NaN", "Infinity"):
        try:
            calculate_quotation_pricing([{"id": "asset-1", "display_cost_pm": value}])
        except ValueError:
            continue
        raise AssertionError(f"Expected invalid amount {value} to be rejected")
