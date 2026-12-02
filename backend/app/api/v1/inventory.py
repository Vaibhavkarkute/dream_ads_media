import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.runtime import kernel
from app.db import get_db
from app.models.entities import Area, Booking, BookingReview, City, MediaAsset, MediaAvailability, MediaCategory, MediaImage, MediaPricing, VendorProfile
from app.services.media_storage import private_media_url

router = APIRouter(tags=["inventory"])


@router.get("/inventory")
def list_inventory(
    area: Optional[str] = None,
    format_code: Optional[Literal["FL", "NL", "BL", "LED"]] = None,
    min_price: Optional[float] = Query(default=None, ge=0),
    max_price: Optional[float] = Query(default=None, ge=0),
    immediate_only: bool = False,
    start_date: Optional[datetime.date] = None,
    end_date: Optional[datetime.date] = None,
    limit: int = Query(default=24, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_db),
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(status_code=422, detail="min_price must not exceed max_price.")
    if (start_date is None) != (end_date is None):
        raise HTTPException(status_code=422, detail="Provide both start_date and end_date.")
    if start_date and end_date and end_date < start_date:
        raise HTTPException(status_code=422, detail="end_date must be on or after start_date.")
    if start_date and start_date < datetime.date.today():
        raise HTTPException(status_code=422, detail="Campaign availability cannot start in the past.")

    items = kernel.filter_inventory(
        area=area,
        format_code=format_code,
        min_price=min_price,
        max_price=max_price,
        immediate_only=immediate_only,
    )
    if start_date and end_date:
        items = [
            item
            for item in items
            if kernel.booking_engine.check_asset_availability(item, start_date, end_date)["available"]
        ]
    # Only approved, non-demo database listings from approved vendors are added
    # to public search; vendor submissions remain private while under review.
    rows = session.execute(
        select(MediaAsset, Area, City, MediaCategory, MediaPricing, VendorProfile)
        .join(Area, Area.id == MediaAsset.area_id)
        .join(City, City.id == MediaAsset.city_id)
        .join(MediaCategory, MediaCategory.id == MediaAsset.category_id)
        .join(MediaPricing, MediaPricing.asset_id == MediaAsset.id)
        .join(VendorProfile, VendorProfile.id == MediaAsset.vendor_id)
        .where(MediaAsset.verification_status == "Approved", MediaAsset.is_demo_data.is_(False),
               MediaAsset.is_deleted.is_(False), VendorProfile.verification_status == "Approved",
               VendorProfile.is_deleted.is_(False), MediaPricing.is_deleted.is_(False))
    ).all()
    today = datetime.date.today()
    now = datetime.datetime.utcnow()
    persisted = []
    for asset, area_row, city_row, category, pricing, vendor in rows:
        windows = session.scalars(select(MediaAvailability).where(
            MediaAvailability.asset_id == asset.id, MediaAvailability.is_deleted.is_(False),
            MediaAvailability.status == "Available",
        )).all()
        bookings = session.scalars(select(Booking).where(
            Booking.asset_id == asset.id, Booking.status.in_(["Awaiting Approval", "Payment Pending", "Confirmed", "In Execution"]),
            Booking.is_deleted.is_(False), Booking.end_date >= today,
        )).all()
        bookings = [booking for booking in bookings if booking.status in {"Confirmed", "In Execution"}
                    or (booking.hold_expires_at is not None and booking.hold_expires_at > now)]
        if start_date and end_date:
            available = any(w.available_from <= end_date and (w.available_to is None or w.available_to >= start_date) for w in windows)
            occupied = any(b.start_date <= end_date and b.end_date >= start_date for b in bookings)
            if not available or occupied:
                continue
        occupied_today = any(b.start_date <= today <= b.end_date for b in bookings)
        is_immediate = not occupied_today and any(w.is_immediate and w.available_from <= today and (w.available_to is None or w.available_to >= today) for w in windows)
        cover_image = session.scalar(select(MediaImage).where(
            MediaImage.asset_id == asset.id, MediaImage.is_deleted.is_(False)
        ).order_by(MediaImage.is_primary.desc(), MediaImage.id.asc()).limit(1))
        item = {
            "id": asset.asset_code, "sr_no": asset.asset_code, "city": city_row.name, "area": area_row.name,
            "media_category": category.name, "title": asset.title, "format_code": asset.format_type,
            "format_label": asset.format_type, "is_digital": asset.is_digital, "width_ft": asset.width_ft,
            "height_ft": asset.height_ft, "qty": asset.quantity, "area_sqft": asset.area_sqft,
            "display_cost_pm": float(pricing.display_cost_monthly), "installation_cost": float(pricing.installation_charge),
            "printing_cost": float(pricing.printing_charge), "availability": "Immediate" if is_immediate else "Check dates",
            "is_immediate": is_immediate, "remark": asset.remark or "", "lat": asset.latitude, "lng": asset.longitude,
            "vendor_name": vendor.business_name, "vendor_verified": True, "status": "Approved",
            "image_url": private_media_url(cover_image.s3_url) if cover_image else None,
            "min_booking_days": pricing.min_booking_days, "is_demo_data": False,
        }
        if area and area.casefold() not in area_row.name.casefold():
            continue
        if format_code and asset.format_type != format_code:
            continue
        if min_price is not None and float(pricing.display_cost_monthly) < min_price:
            continue
        if max_price is not None and float(pricing.display_cost_monthly) > max_price:
            continue
        if immediate_only and not is_immediate:
            continue
        persisted.append(item)
    items.extend(persisted)
    total = len(items)
    return {"total": total, "limit": limit, "offset": offset, "items": items[offset : offset + limit]}


@router.get("/map/pins")
def get_map_pins(color: Optional[str] = None, area: Optional[str] = None):
    return kernel.analytics_service.get_map_3color_summary(color_filter=color, area=area)


@router.get("/inventory/forecast")
def get_daily_availability_forecast():
    return kernel.analytics_service.get_daily_availability_forecast()


@router.get("/map/status")
def get_map_inventory_status(session: Session = Depends(get_db)):
    today = datetime.date.today()
    now = datetime.datetime.utcnow()
    all_items = kernel.filter_inventory()
    live_assets = session.scalars(
        select(MediaAsset)
        .join(VendorProfile, VendorProfile.id == MediaAsset.vendor_id)
        .where(MediaAsset.verification_status == "Approved", MediaAsset.is_demo_data.is_(False),
               MediaAsset.is_deleted.is_(False), VendorProfile.verification_status == "Approved",
               VendorProfile.is_deleted.is_(False))
    ).all()
    sold_ids: set[int] = set()
    held_ids: set[int] = set()
    available_ids: set[int] = set()
    upcoming_ids: set[int] = set()
    for asset in live_assets:
        bookings = session.scalars(select(Booking).where(
            Booking.asset_id == asset.id, Booking.is_deleted.is_(False),
            Booking.status.in_(["Awaiting Approval", "Payment Pending", "Confirmed", "In Execution"]),
            Booking.end_date >= today,
        )).all()
        current = [row for row in bookings if row.start_date <= today <= row.end_date]
        confirmed_current = [row for row in current if row.status in {"Confirmed", "In Execution"}]
        active_holds = [row for row in current if row.status in {"Awaiting Approval", "Payment Pending"}
                        and row.hold_expires_at is not None and row.hold_expires_at > now]
        if confirmed_current:
            sold_ids.add(asset.id)
        elif active_holds:
            held_ids.add(asset.id)
        else:
            windows = session.scalars(select(MediaAvailability).where(
                MediaAvailability.asset_id == asset.id, MediaAvailability.is_deleted.is_(False),
                MediaAvailability.status == "Available", MediaAvailability.is_immediate.is_(True),
                MediaAvailability.available_from <= today,
                (MediaAvailability.available_to.is_(None)) | (MediaAvailability.available_to >= today),
            )).all()
            if windows:
                available_ids.add(asset.id)
        if any(row.status in {"Confirmed", "In Execution"} and row.start_date > today for row in bookings):
            upcoming_ids.add(asset.id)
    expired = session.scalar(select(func.count(MediaAsset.id)).where(
        MediaAsset.is_demo_data.is_(False), MediaAsset.is_deleted.is_(False),
        ((MediaAsset.municipal_permit_expires_at.is_not(None)) & (MediaAsset.municipal_permit_expires_at < today))
        | ((MediaAsset.structural_certificate_expires_at.is_not(None)) & (MediaAsset.structural_certificate_expires_at < today)),
    )) or 0
    demo_count = sum(1 for item in all_items if item.get("is_demo_data"))
    return {"total_listed": len(live_assets) + demo_count, "live_inventory_count": len(live_assets),
            "demo_inventory_count": demo_count, "available_now": len(available_ids),
            "sold_out_now": len(sold_ids), "held_now": len(held_ids),
            "upcoming_bookings": len(upcoming_ids), "expired": expired,
            "note": "Live counts include approved non-demo inventory only. Available means an immediate availability window with no active hold or confirmed booking today. Sample listings are counted separately and cannot be reserved.",
            "live_database_inventory_present": bool(live_assets)}


@router.get("/qr/{qr_token_or_asset_id}")
def resolve_qr_asset(qr_token_or_asset_id: str, session: Session = Depends(get_db)):
    try:
        resolved = kernel.qr_service.resolve_scanned_qr(qr_token_or_asset_id, kernel.inventory)
        # resolve_scanned_qr wraps the placement as {"scan_event", "asset", "qr_metadata"}. The scan
        # page renders the placement itself, and the internal scan event (scanner IP) stays server-side.
        result = resolved["asset"]
        today = datetime.date.today()
        current = []
        persisted_asset = session.scalar(select(MediaAsset).where(MediaAsset.asset_code == result.get("id"), MediaAsset.is_deleted.is_(False)))
        if persisted_asset:
            persisted_bookings = session.scalars(select(Booking).where(
                Booking.asset_id == persisted_asset.id, Booking.status.in_(["Confirmed", "In Execution"]),
                Booking.is_deleted.is_(False), Booking.end_date >= today,
            )).all()
            current.extend({"start_date": row.start_date.isoformat(), "end_date": row.end_date.isoformat()} for row in persisted_bookings if row.start_date <= today <= row.end_date)
        availability_status = "Sold out" if current else ("Indicative · confirm dates" if result.get("is_demo_data") else "Available now")
        return {**result, "booking_status": availability_status,
                "available_from": (max(row["end_date"] for row in current) if current else today.isoformat()),
                "can_request_booking": not current,
                "booking_note": "Availability is checked again before a booking is confirmed."}
    except (KeyError, PermissionError, ValueError):
        raise HTTPException(status_code=404, detail="Approved inventory QR code not found.")


GOOGLE_MAPS_REVIEW_URL = "https://www.google.com/maps/search/?api=1&query=DreamsAdverstings+Pune+Maharashtra"


@router.get("/reviews")
def list_verified_reviews(session: Session = Depends(get_db)):
    """Published reviews of completed bookings, newest first, with averages over every published review."""
    from app.api.v1.bookings import review_payload

    published = select(BookingReview).where(BookingReview.status == "Published", BookingReview.is_deleted.is_(False))
    stats = session.execute(select(func.count(BookingReview.id), func.avg(BookingReview.rating),
                                   func.avg(BookingReview.visibility_rating), func.avg(BookingReview.mounting_quality_rating))
                            .where(BookingReview.status == "Published", BookingReview.is_deleted.is_(False))).one()
    rows = session.scalars(published.order_by(BookingReview.created_at.desc()).limit(50)).all()
    count = int(stats[0] or 0)
    return {"total_verified_reviews": count,
            "average_rating": round(float(stats[1] or 0), 2),
            "average_visibility_rating": round(float(stats[2] or 0), 2),
            "average_mounting_quality_rating": round(float(stats[3] or 0), 2),
            "google_maps_hq_review_url": GOOGLE_MAPS_REVIEW_URL,
            "reviews": [review_payload(session, row) for row in rows]}
