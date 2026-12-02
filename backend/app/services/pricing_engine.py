from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Dict, List

from app.core.config import settings

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def _decimal(value, field: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{field} must be a valid amount.") from None
    if not result.is_finite() or result < ZERO:
        raise ValueError(f"{field} must be finite and non-negative.")
    return result


def _q(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def calculate_quotation_pricing(
    items: List[Dict],
    additional_services_inr=0,
    commission_rate=settings.PLATFORM_COMMISSION_RATE,
    gst_rate=settings.GST_TAX_RATE,
    place_of_supply_state_code: str = "27",
    company_state_code: str = "27",
) -> Dict:
    """Calculate an authoritative estimate using Decimal until JSON serialization.

    Monetary inputs should be strings or decimals where possible. The public response
    remains JSON-number compatible, but no intermediate calculation passes through
    binary floating point.
    """
    if not items:
        raise ValueError("Quotation must include at least one media asset.")

    subtotal_display = ZERO
    installation_total = ZERO
    printing_total = ZERO
    production_total = ZERO
    line_items = []

    for item in items:
        duration_months = int(item.get("duration_months", 1))
        if duration_months < 1:
            raise ValueError("Campaign duration must be at least one month.")
        monthly_rate = _decimal(item["display_cost_pm"], "Monthly media rate")
        is_digital = bool(item.get("is_digital", False)) or item.get("format_code") == "LED"
        area_sqft = _decimal(item.get("area_sqft", 400), "Display area")
        inst_charge = ZERO if is_digital else _decimal(
            item.get("installation_cost", area_sqft * Decimal("4.00")), "Installation charge"
        )
        print_charge = ZERO if is_digital else _decimal(
            item.get("printing_cost", area_sqft * Decimal("12.00")), "Printing charge"
        )
        prod_charge = _decimal(item.get("production_cost", 0), "Production charge")

        display_line = _q(monthly_rate * Decimal(duration_months))
        inst_charge, print_charge, prod_charge = map(_q, (inst_charge, print_charge, prod_charge))
        line_total = _q(display_line + inst_charge + print_charge + prod_charge)
        subtotal_display += display_line
        installation_total += inst_charge
        printing_total += print_charge
        production_total += prod_charge

        line_items.append({
            "asset_id": item["id"],
            "title": item.get("title", item["id"]),
            "format_code": item.get("format_code", "FL"),
            "area_sqft": float(area_sqft),
            "duration_months": duration_months,
            "monthly_rate": float(_q(monthly_rate)),
            "display_subtotal": float(display_line),
            "installation_charge": float(inst_charge),
            "printing_charge": float(print_charge),
            "production_charge": float(prod_charge),
            "line_total": float(line_total),
        })

    add_services = _q(_decimal(additional_services_inr, "Additional services"))
    commission_rate_dec = _decimal(commission_rate, "Platform commission rate")
    gst_rate_dec = _decimal(gst_rate, "GST rate")
    if commission_rate_dec > 1 or gst_rate_dec > 1:
        raise ValueError("Commission and GST rates must be decimal fractions between 0 and 1.")

    base_cost = _q(subtotal_display + installation_total + printing_total + production_total + add_services)
    platform_commission = _q(subtotal_display * commission_rate_dec)
    taxable_amount = _q(base_cost + platform_commission)
    gst_amount = _q(taxable_amount * gst_rate_dec)
    intra_state = str(place_of_supply_state_code).strip() == str(company_state_code).strip()
    if intra_state:
        cgst_amount = _q(gst_amount / Decimal("2"))
        sgst_amount = gst_amount - cgst_amount
        igst_amount = ZERO
    else:
        cgst_amount = sgst_amount = ZERO
        igst_amount = gst_amount
    grand_total = _q(taxable_amount + cgst_amount + sgst_amount + igst_amount)

    return {
        "currency": "INR",
        "line_items": line_items,
        "subtotal_display": float(_q(subtotal_display)),
        "installation_total": float(_q(installation_total)),
        "printing_total": float(_q(printing_total)),
        "production_total": float(_q(production_total)),
        "additional_services_total": float(add_services),
        "platform_commission_rate": float(commission_rate_dec),
        "platform_commission": float(platform_commission),
        "taxable_amount": float(taxable_amount),
        "gst_rate": float(gst_rate_dec),
        "place_of_supply_state_code": str(place_of_supply_state_code),
        "supply_type": "Intra-State (CGST+SGST)" if intra_state else "Inter-State (IGST)",
        "cgst_amount": float(cgst_amount),
        "sgst_amount": float(sgst_amount),
        "igst_amount": float(igst_amount),
        "gst_amount": float(gst_amount),
        "grand_total": float(grand_total),
    }
