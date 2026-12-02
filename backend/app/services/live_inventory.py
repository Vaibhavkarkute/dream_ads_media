"""Resolve the placements a customer can price, request or reserve.

Live database listings (approved listing, approved vendor, current permits, live pricing) always win. The
illustrative seed fixtures are only a fallback for codes that are not live, and they stay flagged ``is_demo_data``
so holds and payments refuse them. In production the fixture list is empty, so only real listings resolve.
"""
from __future__ import annotations

import datetime as dt
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Area, City, LEDScreenConfig, MediaAsset, MediaCategory, MediaPricing, VendorProfile

DEFAULT_LED_MAX_SLOTS = 12


def live_listing_records(session: Session, codes: Iterable[str]) -> dict[str, dict]:
    codes = sorted(set(codes))
    if not codes:
        return {}
    today = dt.date.today()
    rows = session.execute(
        select(MediaAsset, Area, City, MediaCategory, MediaPricing, VendorProfile)
        .join(Area, Area.id == MediaAsset.area_id)
        .join(City, City.id == MediaAsset.city_id)
        .join(MediaCategory, MediaCategory.id == MediaAsset.category_id)
        .join(MediaPricing, MediaPricing.asset_id == MediaAsset.id)
        .join(VendorProfile, VendorProfile.id == MediaAsset.vendor_id)
        .where(
            MediaAsset.asset_code.in_(codes), MediaAsset.verification_status == "Approved",
            MediaAsset.is_demo_data.is_(False), MediaAsset.is_deleted.is_(False),
            VendorProfile.verification_status == "Approved", VendorProfile.is_deleted.is_(False),
            MediaPricing.is_deleted.is_(False),
            (MediaAsset.municipal_permit_expires_at.is_(None) | (MediaAsset.municipal_permit_expires_at >= today)),
            (MediaAsset.structural_certificate_expires_at.is_(None) | (MediaAsset.structural_certificate_expires_at >= today)),
        )
    ).all()
    led_slots = {row.asset_id: row.max_slots for row in session.scalars(
        select(LEDScreenConfig).where(LEDScreenConfig.asset_id.in_([asset.id for asset, *_ in rows]))).all()} if rows else {}
    records = {}
    for asset, area, city, category, pricing, vendor in rows:
        is_digital = bool(asset.is_digital) or asset.format_type == "LED"
        records[asset.asset_code] = {
            "id": asset.asset_code, "title": asset.title, "area": area.name, "city": city.name,
            "media_category": category.name, "format_code": asset.format_type, "is_digital": is_digital,
            "area_sqft": asset.area_sqft, "display_cost_pm": float(pricing.display_cost_monthly),
            "installation_cost": float(pricing.installation_charge), "printing_cost": float(pricing.printing_charge),
            "production_cost": float(pricing.production_charge), "min_booking_days": pricing.min_booking_days,
            "vendor_name": vendor.business_name, "vendor_verified": True, "status": "Approved", "is_demo_data": False,
            "led_max_slots": led_slots.get(asset.id, DEFAULT_LED_MAX_SLOTS) if is_digital else None,
        }
    return records


def resolve_placements(session: Session, codes: Iterable[str], demo_inventory: Iterable[dict]) -> dict[str, dict]:
    codes = set(codes)
    records = live_listing_records(session, codes)
    for item in demo_inventory:
        if item.get("id") in codes and item["id"] not in records:
            records[item["id"]] = item
    return records


def led_max_slots(record: dict, demo_screen_configs: dict) -> int:
    if record.get("led_max_slots"):
        return int(record["led_max_slots"])
    config = demo_screen_configs.get(record.get("id"))
    return int(config["max_slots"]) if config else DEFAULT_LED_MAX_SLOTS
