"""Vendor-scoped operational dashboard and inventory endpoints."""

import datetime as dt
import secrets
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.runtime import kernel
from app.core.dependencies import require_portal_scope
from app.db import get_db
from app.core.config import settings
from app.models.entities import (
    Area, Booking, BookingReview, CampaignExecution, CampaignOrderRequest, City, Enquiry,
    MediaAsset, MediaAvailability, MediaCategory, MediaImage, MediaPricing,
    ProofOfDisplay, User, VendorProfile,
)
from app.services.dashboard_service import get_vendor_dashboard_snapshot
from app.services.notifications import notify_roles
from app.services.media_storage import private_media_url

router = APIRouter(prefix="/vendor", tags=["vendor dashboard"])


@router.get("/dashboard")
def vendor_dashboard(user=Depends(require_portal_scope("VENDOR")), session: Session = Depends(get_db)):
    try:
        user_id = int(user.get("sub", ""))
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid vendor account.")
    return get_vendor_dashboard_snapshot(session, user_id, kernel.inventory)


class AssetSubmission(BaseModel):
    title: str = Field(min_length=8, max_length=512)
    area: str = Field(min_length=2, max_length=128)
    format_type: Literal["FL", "NL", "BL", "LED"]
    width_ft: Decimal = Field(gt=0, le=500)
    height_ft: Decimal = Field(gt=0, le=500)
    monthly_rate_inr: Decimal = Field(gt=0, le=100_000_000)
    latitude: float = Field(ge=18.0, le=19.5)
    longitude: float = Field(ge=72.5, le=75.0)
    remark: str = Field(default="", max_length=255)


class AvailabilityWindow(BaseModel):
    available_from: dt.date
    available_to: dt.date | None = None
    status: Literal["Available", "Blocked"] = "Available"


class ProofSubmission(BaseModel):
    object_key: str = Field(min_length=1, max_length=512, pattern=r"^uploads/[A-Za-z0-9_-]{20,64}\.(jpg|jpeg|png|webp|tif|tiff)$")
    gps_lat: float | None = Field(default=None, ge=18.0, le=19.5)
    gps_lng: float | None = Field(default=None, ge=72.5, le=75.0)


def _vendor_profile(session: Session, user_id: int) -> VendorProfile:
    profile = session.scalar(select(VendorProfile).where(
        VendorProfile.user_id == user_id, VendorProfile.is_deleted.is_(False)
    ))
    if profile is None:
        raise HTTPException(status_code=403, detail="A verified vendor profile is required to manage inventory.")
    return profile


@router.get("/assets")
def list_vendor_assets(user=Depends(require_portal_scope("VENDOR")), session: Session = Depends(get_db)):
    profile = _vendor_profile(session, int(user["sub"]))
    assets = session.scalars(select(MediaAsset).where(
        MediaAsset.vendor_id == profile.id, MediaAsset.is_deleted.is_(False), MediaAsset.is_demo_data.is_(False)
    ).order_by(MediaAsset.created_at.desc())).all()
    result = []
    for asset in assets:
        pricing = session.scalar(select(MediaPricing).where(MediaPricing.asset_id == asset.id, MediaPricing.is_deleted.is_(False)))
        area = session.get(Area, asset.area_id)
        images = session.scalars(select(MediaImage).where(
            MediaImage.asset_id == asset.id, MediaImage.is_deleted.is_(False)
        ).order_by(MediaImage.is_primary.desc(), MediaImage.id.asc()).limit(6)).all()
        windows = session.scalars(select(MediaAvailability).where(
            MediaAvailability.asset_id == asset.id, MediaAvailability.is_deleted.is_(False)
        ).order_by(MediaAvailability.available_from.asc())).all()
        result.append({
            "id": asset.id, "asset_code": asset.asset_code, "title": asset.title,
            "format_type": asset.format_type, "width_ft": asset.width_ft, "height_ft": asset.height_ft,
            "verification_status": asset.verification_status,
            "monthly_rate_inr": float(pricing.display_cost_monthly) if pricing else None,
            "installation_charge_inr": float(pricing.installation_charge) if pricing else 0,
            "printing_charge_inr": float(pricing.printing_charge) if pricing else 0,
            "area": area.name if area else "Pune",
            "latitude": asset.latitude, "longitude": asset.longitude,
            "images": [{"url": url, "caption": image.caption, "primary": image.is_primary}
                       for image in images if (url := private_media_url(image.s3_url))],
            "availability": [{"id": w.id, "from": w.available_from.isoformat(), "to": w.available_to.isoformat() if w.available_to else None, "status": w.status} for w in windows],
        })
    return result


class AssetImageSubmission(BaseModel):
    object_key: str = Field(min_length=1, max_length=512, pattern=r"^uploads/[A-Za-z0-9_-]{20,64}\.(jpg|jpeg|png|webp)$")
    caption: str = Field(default="", max_length=255)
    primary: bool = False


@router.post("/assets/{asset_id}/images", status_code=status.HTTP_201_CREATED)
def attach_vendor_asset_photo(asset_id: int, payload: AssetImageSubmission,
                              user=Depends(require_portal_scope("VENDOR")), session: Session = Depends(get_db)):
    profile = _vendor_profile(session, int(user["sub"]))
    asset = session.scalar(select(MediaAsset).where(
        MediaAsset.id == asset_id, MediaAsset.vendor_id == profile.id,
        MediaAsset.is_demo_data.is_(False), MediaAsset.is_deleted.is_(False),
    ).with_for_update())
    if asset is None:
        raise HTTPException(status_code=404, detail="Live media property not found for this vendor.")
    if not settings.AWS_S3_BUCKET_NAME:
        raise HTTPException(status_code=503, detail="Private photo storage is not configured for this environment.")
    try:
        import boto3
        boto3.client("s3", region_name=settings.AWS_REGION).head_object(Bucket=settings.AWS_S3_BUCKET_NAME, Key=payload.object_key)
    except Exception as exc:
        response_status = getattr(exc, "response", {}).get("ResponseMetadata", {}).get("HTTPStatusCode")
        if response_status == 404:
            raise HTTPException(status_code=422, detail="Uploaded photo was not found in private object storage.") from exc
        raise HTTPException(status_code=503, detail="Photo storage could not verify the upload.") from exc
    if payload.primary:
        for existing in session.scalars(select(MediaImage).where(
            MediaImage.asset_id == asset.id, MediaImage.is_deleted.is_(False)
        ).with_for_update()).all():
            existing.is_primary = False
    image = MediaImage(asset_id=asset.id, s3_url=payload.object_key,
                       caption=payload.caption.strip() or asset.title, is_primary=payload.primary)
    session.add(image)
    session.commit()
    session.refresh(image)
    return {"id": image.id, "asset_id": asset.id, "url": private_media_url(image.s3_url),
            "caption": image.caption, "primary": image.is_primary}


@router.get("/map")
def vendor_map(user=Depends(require_portal_scope("VENDOR")), session: Session = Depends(get_db)):
    """Return only this vendor's persisted media pins with current booking state."""
    profile = _vendor_profile(session, int(user["sub"]))
    assets = session.scalars(select(MediaAsset).where(
        MediaAsset.vendor_id == profile.id, MediaAsset.is_deleted.is_(False), MediaAsset.is_demo_data.is_(False)
    ).order_by(MediaAsset.area_id, MediaAsset.title)).all()
    today = dt.date.today()
    points = []
    for asset in assets:
        area = session.get(Area, asset.area_id)
        current = session.scalars(select(Booking).where(
            Booking.asset_id == asset.id, Booking.is_deleted.is_(False),
            Booking.start_date <= today, Booking.end_date >= today,
            Booking.status.in_(["Confirmed", "In Execution"]),
        ).order_by(Booking.start_date.asc()).limit(1)).first()
        customer = session.get(User, current.customer_id) if current else None
        holds = session.scalars(select(Booking).where(
            Booking.asset_id == asset.id, Booking.is_deleted.is_(False),
            Booking.start_date <= today, Booking.end_date >= today,
            Booking.status.in_(["Awaiting Approval", "Payment Pending"]),
            Booking.hold_expires_at > dt.datetime.utcnow(),
        ).order_by(Booking.hold_expires_at.asc()).limit(1)).first()
        next_booking = session.scalars(select(Booking).where(
            Booking.asset_id == asset.id, Booking.is_deleted.is_(False),
            Booking.start_date > today, Booking.status.in_(["Confirmed", "In Execution"]),
        ).order_by(Booking.start_date.asc()).limit(1)).first()
        window = session.scalars(select(MediaAvailability).where(
            MediaAvailability.asset_id == asset.id, MediaAvailability.is_deleted.is_(False),
            MediaAvailability.status == "Available", MediaAvailability.available_from <= today,
            (MediaAvailability.available_to.is_(None) | (MediaAvailability.available_to >= today)),
        ).order_by(MediaAvailability.available_from.desc()).limit(1)).first()
        state = "SOLD" if current else "ON_HOLD" if holds else "AVAILABLE" if asset.verification_status == "Approved" and window else "PENDING_APPROVAL" if asset.verification_status != "Approved" else "CHECK_DATES"
        points.append({
            "asset_id": asset.id, "asset_code": asset.asset_code, "title": asset.title,
            "area": area.name if area else "Pune", "latitude": asset.latitude, "longitude": asset.longitude,
            "verification_status": asset.verification_status, "state": state,
            "current_booking": ({
                "booking_code": current.booking_code, "start_date": current.start_date.isoformat(),
                "end_date": current.end_date.isoformat(), "status": current.status,
                "customer_name": customer.full_name if customer else "Customer record unavailable",
                "customer_email": customer.email if customer else None,
            } if current else None),
            "hold_expires_at": holds.hold_expires_at.isoformat() if holds and holds.hold_expires_at else None,
            "next_booking_start": next_booking.start_date.isoformat() if next_booking else None,
            "available_from": window.available_from.isoformat() if window else None,
        })
    return {"scope": "vendor_owned_live_assets_only", "observed_at": dt.datetime.utcnow().isoformat(),
            "counts": {key.lower(): sum(1 for point in points if point["state"] == key)
                       for key in ["AVAILABLE", "SOLD", "ON_HOLD", "PENDING_APPROVAL", "CHECK_DATES"]},
            "points": points}


@router.get("/orders")
def vendor_campaign_orders(user=Depends(require_portal_scope("VENDOR")), session: Session = Depends(get_db)):
    """Show a vendor only campaign requests that include that vendor's own assets."""
    profile = _vendor_profile(session, int(user["sub"]))
    assets = session.scalars(select(MediaAsset).where(
        MediaAsset.vendor_id == profile.id, MediaAsset.is_deleted.is_(False)
    )).all()
    codes = {asset.asset_code for asset in assets if not asset.is_demo_data and asset.verification_status == "Approved"}
    if not codes:
        return []
    rows = session.scalars(select(CampaignOrderRequest).where(
        CampaignOrderRequest.is_deleted.is_(False)
    ).order_by(CampaignOrderRequest.created_at.desc()).limit(500)).all()
    customer_ids = {int(row.customer_subject) for row in rows if row.customer_subject.isdigit()}
    customers = {row.id: row for row in session.scalars(select(User).where(User.id.in_(customer_ids))).all()} if customer_ids else {}
    result = []
    for order in rows:
        matched = [item for item in order.items_snapshot if str(item.get("asset_id")) in codes]
        if not matched:
            continue
        matched_codes = [str(item.get("asset_id")) for item in matched]
        matched_assets = {asset.asset_code: asset for asset in assets if asset.asset_code in matched_codes}
        image_by_code = {}
        for code, asset in matched_assets.items():
            image = session.scalar(select(MediaImage).where(
                MediaImage.asset_id == asset.id, MediaImage.is_deleted.is_(False)
            ).order_by(MediaImage.is_primary.desc(), MediaImage.id.asc()).limit(1))
            if image:
                image_by_code[code] = private_media_url(image.s3_url)
        matched = [{**item, "image_url": image_by_code.get(str(item.get("asset_id")))} for item in matched]
        customer = customers.get(int(order.customer_subject)) if order.customer_subject.isdigit() else None
        result.append({
            "order_id": order.order_id, "status": order.status,
            "start_date": order.start_date.isoformat(), "end_date": order.end_date.isoformat(),
            "payment_status": order.payment_status,
            "customer": {"name": customer.full_name, "email": customer.email} if customer else None,
            "items": matched,
            "campaign_estimate_inr": float(order.final_total_inr or order.total_inr),
            "estimate_scope": "Whole campaign total; not vendor payout or settlement.",
            "created_at": order.created_at.isoformat() if order.created_at else None,
        })
    return result


@router.get("/enquiries")
def vendor_enquiries(user=Depends(require_portal_scope("VENDOR")), session: Session = Depends(get_db)):
    profile = _vendor_profile(session, int(user["sub"]))
    codes = session.scalars(select(MediaAsset.asset_code).where(
        MediaAsset.vendor_id == profile.id, MediaAsset.is_deleted.is_(False), MediaAsset.is_demo_data.is_(False)
    )).all()
    if not codes:
        return []
    rows = session.scalars(select(Enquiry).where(
        Enquiry.asset_code.in_(codes), Enquiry.is_deleted.is_(False)
    ).order_by(Enquiry.created_at.desc()).limit(250)).all()
    return [{"id": row.id, "enquiry_code": row.enquiry_code, "asset_code": row.asset_code,
             "contact_name": row.contact_name, "contact_email": row.contact_email,
             "contact_phone": row.contact_phone, "company_name": row.company_name,
             "message": row.message, "status": row.status,
             "start_date": row.requested_start.isoformat() if row.requested_start else None,
             "end_date": row.requested_end.isoformat() if row.requested_end else None,
             "estimate_total_inr": float(row.estimate_total_inr) if row.estimate_total_inr is not None else None,
             "created_at": row.created_at.isoformat()} for row in rows]


@router.post("/assets", status_code=status.HTTP_201_CREATED)
def submit_vendor_asset(payload: AssetSubmission, user=Depends(require_portal_scope("VENDOR")), session: Session = Depends(get_db)):
    profile = _vendor_profile(session, int(user["sub"]))
    city = session.scalar(select(City).where(City.name == "Pune", City.is_deleted.is_(False)))
    if city is None:
        city = City(name="Pune", state="Maharashtra", is_active=True)
        session.add(city)
        session.flush()
    area = session.scalar(select(Area).where(Area.city_id == city.id, Area.name == payload.area.strip(), Area.is_deleted.is_(False)))
    if area is None:
        area = Area(city_id=city.id, name=payload.area.strip(), center_lat=payload.latitude, center_lng=payload.longitude)
        session.add(area)
        session.flush()
    digital = payload.format_type == "LED"
    category_name = "Digital Out of Home" if digital else "Outdoor Hoardings"
    category_slug = category_name.lower().replace(" ", "-")
    category = session.scalar(select(MediaCategory).where(MediaCategory.slug == category_slug, MediaCategory.is_deleted.is_(False)))
    if category is None:
        category = MediaCategory(slug=category_slug, name=category_name, is_digital=digital)
        session.add(category)
        session.flush()
    asset = MediaAsset(
        asset_code=f"DA-VND-{secrets.token_hex(5).upper()}", vendor_id=profile.id, city_id=city.id,
        area_id=area.id, category_id=category.id, title=payload.title.strip(), format_type=payload.format_type,
        is_digital=digital, width_ft=float(payload.width_ft), height_ft=float(payload.height_ft),
        quantity=1, area_sqft=float(payload.width_ft * payload.height_ft), latitude=payload.latitude,
        longitude=payload.longitude, verification_status="Pending Verification", is_demo_data=False,
        remark=payload.remark.strip() or None,
    )
    session.add(asset)
    session.flush()
    session.add(MediaPricing(
        asset_id=asset.id, display_cost_monthly=payload.monthly_rate_inr,
        installation_charge=Decimal("0.00"), printing_charge=Decimal("0.00"),
        production_charge=Decimal("0.00"), min_booking_days=30, currency="INR",
    ))
    session.add(MediaAvailability(asset_id=asset.id, available_from=dt.date.today(), is_immediate=True, status="Available"))
    notify_roles(session, {"owner", "inventory_manager", "vendor_manager"},
                 event_type="vendor_asset_review", title="Vendor submitted a new media placement",
                 body=f"{asset.asset_code} · {asset.title} ({payload.area}). Review the coordinates, permits, photos and rate before publishing.")
    session.commit()
    session.refresh(asset)
    return {"id": asset.id, "asset_code": asset.asset_code, "title": asset.title,
            "verification_status": asset.verification_status,
            "message": "Submitted for review. This listing stays private until an admin approves it."}


@router.post("/assets/{asset_id}/availability", status_code=status.HTTP_201_CREATED)
def add_availability_window(asset_id: int, payload: AvailabilityWindow, user=Depends(require_portal_scope("VENDOR")), session: Session = Depends(get_db)):
    profile = _vendor_profile(session, int(user["sub"]))
    asset = session.scalar(select(MediaAsset).where(
        MediaAsset.id == asset_id, MediaAsset.vendor_id == profile.id, MediaAsset.is_deleted.is_(False)
    ).with_for_update())
    if asset is None:
        raise HTTPException(status_code=404, detail="Vendor media asset not found.")
    if payload.available_to and payload.available_to < payload.available_from:
        raise HTTPException(status_code=422, detail="available_to must be on or after available_from.")
    window = MediaAvailability(asset_id=asset.id, available_from=payload.available_from,
        available_to=payload.available_to, is_immediate=payload.available_from <= dt.date.today(), status=payload.status)
    session.add(window)
    session.commit()
    session.refresh(window)
    return {"id": window.id, "asset_id": asset.id, "from": window.available_from.isoformat(),
            "to": window.available_to.isoformat() if window.available_to else None, "status": window.status}


@router.post("/bookings/{booking_code}/proof", status_code=status.HTTP_201_CREATED)
def submit_proof_of_display(booking_code: str, payload: ProofSubmission,
                            user=Depends(require_portal_scope("VENDOR")), session: Session = Depends(get_db)):
    profile = _vendor_profile(session, int(user["sub"]))
    booking = session.scalar(
        select(Booking).join(MediaAsset, MediaAsset.id == Booking.asset_id).where(
            Booking.booking_code == booking_code, Booking.is_deleted.is_(False),
            Booking.status.in_(["Confirmed", "In Execution", "Completed"]),
            MediaAsset.vendor_id == profile.id, MediaAsset.is_deleted.is_(False),
        ).with_for_update()
    )
    if booking is None:
        raise HTTPException(status_code=404, detail="An active booking for this vendor was not found.")
    if not settings.AWS_S3_BUCKET_NAME:
        raise HTTPException(status_code=503, detail="Proof storage is not configured for this environment.")
    try:
        import boto3
        boto3.client("s3", region_name=settings.AWS_REGION).head_object(Bucket=settings.AWS_S3_BUCKET_NAME, Key=payload.object_key)
    except Exception as exc:
        status_code = getattr(exc, "response", {}).get("ResponseMetadata", {}).get("HTTPStatusCode")
        if status_code == 404:
            raise HTTPException(status_code=422, detail="Uploaded proof file was not found in object storage.") from exc
        raise HTTPException(status_code=503, detail="Proof storage could not verify the uploaded file.") from exc

    execution = session.scalar(select(CampaignExecution).where(
        CampaignExecution.booking_id == booking.id, CampaignExecution.is_deleted.is_(False)
    ).with_for_update())
    if execution is None:
        execution = CampaignExecution(booking_id=booking.id, vendor_id=profile.id, execution_status="Proof Uploaded")
        session.add(execution)
        session.flush()
    else:
        execution.execution_status = "Proof Uploaded"
    proof = ProofOfDisplay(execution_id=execution.id, photo_s3_url=payload.object_key,
        gps_lat=payload.gps_lat, gps_lng=payload.gps_lng, admin_approved=False)
    session.add(proof)
    session.commit()
    session.refresh(proof)
    return {"proof_id": proof.id, "booking_code": booking.booking_code,
        "execution_status": execution.execution_status, "admin_approved": proof.admin_approved,
        "message": "Proof uploaded for admin review."}


class ReviewReply(BaseModel):
    reply: str = Field(min_length=5, max_length=1000)


@router.get("/reviews")
def vendor_reviews(user=Depends(require_portal_scope("VENDOR")), session: Session = Depends(get_db)):
    """Published reviews of this vendor's placements, with any reply already posted."""
    from app.api.v1.bookings import review_payload

    profile = _vendor_profile(session, int(user["sub"]))
    rows = session.scalars(select(BookingReview).join(MediaAsset, MediaAsset.id == BookingReview.asset_id).where(
        MediaAsset.vendor_id == profile.id, BookingReview.status == "Published", BookingReview.is_deleted.is_(False),
    ).order_by(BookingReview.created_at.desc()).limit(200)).all()
    return [review_payload(session, row) for row in rows]


@router.patch("/reviews/{review_id}/reply")
def reply_to_review(review_id: int, payload: ReviewReply, user=Depends(require_portal_scope("VENDOR")),
                    session: Session = Depends(get_db)):
    from app.api.v1.bookings import review_payload

    profile = _vendor_profile(session, int(user["sub"]))
    review = session.scalar(select(BookingReview).join(MediaAsset, MediaAsset.id == BookingReview.asset_id).where(
        BookingReview.id == review_id, MediaAsset.vendor_id == profile.id, BookingReview.is_deleted.is_(False),
    ).with_for_update())
    if review is None:
        raise HTTPException(status_code=404, detail="Review not found for your placements.")
    if review.vendor_reply:
        raise HTTPException(status_code=409, detail="A reply was already posted. Contact support to change it.")
    review.vendor_reply = payload.reply.strip()
    review.vendor_replied_at = dt.datetime.utcnow()
    session.commit()
    return review_payload(session, review)
