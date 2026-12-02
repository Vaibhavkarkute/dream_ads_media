"""Validation helpers for marketplace inventory records.

These checks validate shape and arithmetic; they do not establish that a
location, vendor, permit, price, or availability claim is true.
"""

from __future__ import annotations

import math
import datetime
from typing import Any, Dict, Iterable


FORMATS = {"FL", "NL", "BL", "LED"}


def validate_inventory_record(record: Dict[str, Any], *, index: int | None = None) -> None:
    prefix = f"Inventory record {index}: " if index is not None else "Inventory record: "

    def fail(message: str) -> None:
        raise ValueError(prefix + message)

    for key in ("id", "city", "area", "title", "vendor_name"):
        if not isinstance(record.get(key), str) or not record[key].strip():
            fail(f"{key} must be a non-empty string.")

    if record.get("format_code") not in FORMATS:
        fail("format_code must be one of FL, NL, BL, or LED.")
    if not isinstance(record.get("is_demo_data"), bool):
        fail("is_demo_data must explicitly identify demo provenance.")
    if not isinstance(record.get("vendor_verified"), bool):
        fail("vendor_verified must be a boolean.")
    if not isinstance(record.get("status"), str) or not record["status"].strip():
        fail("status must be a non-empty string.")
    availability = record.get("availability")
    if not isinstance(availability, str) or not availability.strip():
        fail("availability must be provided.")
    if availability != "Immediate":
        try:
            datetime.date.fromisoformat(availability[:10])
        except ValueError:
            fail("availability must be 'Immediate' or an ISO date (YYYY-MM-DD).")
    for key in ("municipal_permit_expires_at", "structural_certificate_expires_at"):
        value = record.get(key)
        if value is not None:
            try:
                datetime.date.fromisoformat(str(value)[:10])
            except ValueError:
                fail(f"{key} must be an ISO date (YYYY-MM-DD).")

    def number(key: str, low: float, high: float, *, integer: bool = False) -> float:
        value = record.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            fail(f"{key} must be numeric.")
        value = float(value)
        if not math.isfinite(value) or not low <= value <= high:
            fail(f"{key} must be between {low:g} and {high:g}.")
        if integer and not value.is_integer():
            fail(f"{key} must be a whole number.")
        return value

    width = number("width_ft", 1, 500)
    height = number("height_ft", 1, 500)
    qty = number("qty", 1, 1000, integer=True)
    area = number("area_sqft", 1, 250_000_000)
    if not math.isclose(area, width * height * qty, rel_tol=0.005, abs_tol=1):
        fail("area_sqft must match width_ft × height_ft × qty.")

    number("display_cost_pm", 1, 100_000_000)
    number("installation_cost", 0, 100_000_000)
    number("printing_cost", 0, 100_000_000)
    number("lat", -90, 90)
    number("lng", -180, 180)


def validate_inventory(records: Iterable[Dict[str, Any]]) -> None:
    if not isinstance(records, list) or not records:
        raise ValueError("Inventory seed must be a non-empty JSON array.")
    seen_ids: set[str] = set()
    for index, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            raise ValueError(f"Inventory record {index}: must be an object.")
        validate_inventory_record(record, index=index)
        if record["id"] in seen_ids:
            raise ValueError(f"Inventory record {index}: duplicate id {record['id']!r}.")
        seen_ids.add(record["id"])
