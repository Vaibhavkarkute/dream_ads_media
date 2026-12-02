from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.runtime import kernel
from app.core.config import settings
from app.core.dependencies import require_portal_scope
from app.db import get_db
from app.services.ledger_service import customer_tax_identity
from app.services.live_inventory import led_max_slots, resolve_placements
from app.services.pricing_engine import calculate_quotation_pricing

router = APIRouter(prefix="/pricing", tags=["pricing"])


class PricingItem(BaseModel):
    asset_id: str = Field(min_length=1, max_length=64)
    duration_months: int = Field(default=1, ge=1, le=36)
    slots_requested: int = Field(default=1, ge=1, le=120)


class PricingRequest(BaseModel):
    items: List[PricingItem] = Field(min_length=1, max_length=50)
    additional_services_inr: Decimal = Field(default=Decimal("0"), ge=0, le=100_000_000)
    # Omit to use the signed-in customer's GSTIN state (or the supplier state for unregistered customers).
    place_of_supply_state_code: Optional[str] = Field(default=None, pattern=r"^\d{2}$")


def _place_of_supply(payload: PricingRequest, user: dict, session: Session) -> str:
    if payload.place_of_supply_state_code:
        return payload.place_of_supply_state_code
    if user.get("portal_scope") == "CUSTOMER" and str(user.get("sub", "")).isdigit():
        return customer_tax_identity(session, int(user["sub"]))[0]
    return settings.COMPANY_STATE_CODE


def _build_pricing(payload: PricingRequest, session: Session, place_of_supply: str) -> dict:
    """Build an authoritative, non-persisted quote from live listings (demo fixtures only as a fallback)."""
    asset_ids = [entry.asset_id for entry in payload.items]
    if len(asset_ids) != len(set(asset_ids)):
        raise HTTPException(status_code=422, detail="Each approved asset can appear only once in a pricing request.")

    inventory_by_id = resolve_placements(session, asset_ids, kernel.filter_inventory())
    selected = []
    for request_item in payload.items:
        asset = inventory_by_id.get(request_item.asset_id)
        if asset is None:
            raise HTTPException(status_code=404, detail=f"Approved asset {request_item.asset_id} not found.")
        is_digital = bool(asset.get("is_digital")) or asset.get("format_code") == "LED"
        if request_item.slots_requested > 1 and not is_digital:
            raise HTTPException(status_code=422, detail="Multiple slots can only be requested on digital LED screens.")
        if is_digital:
            max_slots = led_max_slots(asset, kernel.booking_engine.led_engine.screen_configs)
            if request_item.slots_requested > max_slots:
                raise HTTPException(status_code=422, detail=f"This LED placement supports at most {max_slots} slots per request.")
        selected.append(
            {
                **asset,
                "display_cost_pm": Decimal(str(asset["display_cost_pm"])) * request_item.slots_requested,
                "duration_months": request_item.duration_months,
                "slots_requested": request_item.slots_requested,
            }
        )
    try:
        return calculate_quotation_pricing(
            selected,
            payload.additional_services_inr,
            place_of_supply_state_code=place_of_supply,
            company_state_code=settings.COMPANY_STATE_CODE,
        )
    except (ValueError, KeyError):
        raise HTTPException(status_code=422, detail="Pricing request could not be calculated.")


@router.post("/calculate")
def calculate_pricing(
    payload: PricingRequest,
    user=Depends(require_portal_scope("CUSTOMER", "ADMIN", "STAFF")),
    session: Session = Depends(get_db),
):
    """Compatibility pricing endpoint; returns the pricing engine breakdown."""
    return _build_pricing(payload, session, _place_of_supply(payload, user, session))


@router.post("/estimate")
def create_estimate(
    payload: PricingRequest,
    user=Depends(require_portal_scope("CUSTOMER", "ADMIN", "STAFF")),
    session: Session = Depends(get_db),
):
    """Return a pro-forma estimate only; never creates an invoice or receipt."""
    priced = _build_pricing(payload, session, _place_of_supply(payload, user, session))
    line_items = [
        {**line, "slots_requested": request_item.slots_requested}
        for line, request_item in zip(priced["line_items"], payload.items)
    ]
    if priced["additional_services_total"]:
        line_items.append(
            {
                "asset_id": None,
                "title": "Additional campaign services",
                "format_code": "SERVICE",
                "quantity": 1,
                "line_total": priced["additional_services_total"],
            }
        )
    if priced["platform_commission"]:
        line_items.append(
            {
                "asset_id": None,
                "title": "Platform commission",
                "format_code": "FEE",
                "quantity": 1,
                "line_total": priced["platform_commission"],
            }
        )
    tax_lines = (
        [("CGST", priced["cgst_amount"]), ("SGST", priced["sgst_amount"])]
        if priced["supply_type"].startswith("Intra-State")
        else [("IGST", priced["igst_amount"])]
    )
    line_items.extend(
        {"asset_id": None, "title": name, "format_code": "TAX", "quantity": 1, "line_total": amount}
        for name, amount in tax_lines
    )
    return {
        "estimate": {
            "kind": "PRO_FORMA_ESTIMATE",
            "status": "ESTIMATE_ONLY",
            "is_tax_invoice": False,
            "is_payment_receipt": False,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "currency": priced["currency"],
            "line_items": line_items,
            "totals": {key: value for key, value in priced.items() if key not in {"currency", "line_items"}},
            "notes": [
                "This is a non-binding estimate, not a tax invoice or payment request.",
                "Inventory availability, applicable tax treatment, final rates, and service charges must be confirmed before booking.",
            ],
        }
    }
