import datetime
import math
import secrets
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.runtime import kernel
from app.core.dependencies import require_permission, require_portal_scope
from app.db import get_db
from app.models.entities import Area, Booking, BookingReview, MediaAsset, MediaAvailability, MediaPricing, Quotation, QuotationItem, User
from app.core.config import settings
from app.services import ledger_service as ledger
from app.services.live_inventory import led_max_slots, resolve_placements
from app.services.pricing_engine import calculate_quotation_pricing

router = APIRouter(prefix="/bookings", tags=["bookings"])


class BookingHoldRequest(BaseModel):
    asset_id: str = Field(min_length=1, max_length=64)
    start_date: datetime.date
    end_date: datetime.date
    slots_requested: int = Field(default=1, ge=1, le=120)


@router.post("/holds", status_code=201)
def create_booking_hold(
    payload: BookingHoldRequest,
    user=Depends(require_portal_scope("CUSTOMER")),
    session: Session = Depends(get_db),
):
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=422, detail="end_date must be on or after start_date.")
    if payload.start_date < datetime.date.today():
        raise HTTPException(status_code=422, detail="Bookings must start today or later.")
    media = session.scalar(select(MediaAsset).where(MediaAsset.asset_code == payload.asset_id,
        MediaAsset.is_deleted.is_(False), MediaAsset.is_demo_data.is_(False),
        MediaAsset.verification_status == "Approved").with_for_update())
    asset = resolve_placements(session, [payload.asset_id], kernel.filter_inventory()).get(payload.asset_id)
    if asset is None or media is None:
        if asset is not None and asset.get("is_demo_data"):
            raise HTTPException(status_code=409, detail="This is illustrative sample inventory and cannot be booked. Select a verified live placement.")
        raise HTTPException(status_code=404, detail="Approved live placement not found.")
    is_digital = bool(asset.get("is_digital")) or asset.get("format_code") == "LED"
    if payload.slots_requested > 1 and not is_digital:
        raise HTTPException(status_code=422, detail="Multiple slots can only be requested on digital LED screens.")
    if is_digital and payload.slots_requested > led_max_slots(asset, kernel.booking_engine.led_engine.screen_configs):
        raise HTTPException(status_code=422, detail="This LED placement cannot take that many slots.")
    duration_months = max(1, math.ceil((payload.end_date - payload.start_date).days / 30))
    customer_id = int(user["sub"])
    place_of_supply, _gstin = ledger.customer_tax_identity(session, customer_id)
    quote = calculate_quotation_pricing([{**asset, "display_cost_pm": asset["display_cost_pm"] * payload.slots_requested,
                                          "duration_months": duration_months}],
                                        place_of_supply_state_code=place_of_supply, company_state_code=settings.COMPANY_STATE_CODE)
    now = datetime.datetime.utcnow()
    availability = session.scalar(select(MediaAvailability.id).where(
        MediaAvailability.asset_id == media.id, MediaAvailability.status == "Available",
        MediaAvailability.is_deleted.is_(False), MediaAvailability.available_from <= payload.start_date,
        (MediaAvailability.available_to.is_(None) | (MediaAvailability.available_to >= payload.end_date)),
    ).limit(1))
    conflict = session.scalar(select(Booking.id).where(
        Booking.asset_id == media.id, Booking.is_deleted.is_(False),
        Booking.start_date <= payload.end_date, Booking.end_date >= payload.start_date,
        Booking.status.in_(["Confirmed", "In Execution", "Awaiting Approval", "Payment Pending"]),
        (Booking.hold_expires_at.is_(None) | (Booking.hold_expires_at > now)),
    ).limit(1))
    if not availability or conflict:
        raise HTTPException(status_code=409, detail="This placement is no longer available for those dates. Refresh the public inventory map.")
    pricing = session.scalar(select(MediaPricing).where(MediaPricing.asset_id == media.id,
        MediaPricing.is_deleted.is_(False)))
    customer = session.get(User, customer_id)
    if pricing is None or customer is None:
        raise HTTPException(status_code=409, detail="Live pricing or customer account is unavailable for this booking.")
    code = f"BKG-{secrets.token_hex(8).upper()}"
    quotation = Quotation(
        quotation_number=f"BKG-HOLD-{code}", customer_id=customer_id,
        subtotal_display=Decimal(str(quote["subtotal_display"])),
        installation_total=Decimal(str(quote["installation_total"])),
        printing_total=Decimal(str(quote["printing_total"])),
        additional_services_total=Decimal(str(quote["additional_services_total"])),
        platform_commission=Decimal(str(quote["platform_commission"])),
        taxable_amount=Decimal(str(quote["taxable_amount"])),
        gst_amount=Decimal(str(quote["gst_amount"])), grand_total=Decimal(str(quote["grand_total"])),
        valid_until=payload.end_date, status="Quotation Sent",
    )
    session.add(quotation)
    session.flush()
    line = quote["line_items"][0]
    session.add(QuotationItem(
        quotation_id=quotation.id, asset_id=media.id, duration_months=duration_months,
        monthly_rate=Decimal(str(line["monthly_rate"])),
        installation_charge=Decimal(str(line["installation_charge"])),
        printing_charge=Decimal(str(line["printing_charge"])),
        line_total=Decimal(str(line["line_total"])),
    ))
    booking = Booking(
        booking_code=code, quotation_id=quotation.id, customer_id=customer_id, asset_id=media.id,
        start_date=payload.start_date, end_date=payload.end_date, status="Awaiting Approval",
        hold_expires_at=now + datetime.timedelta(minutes=15), total_payable=Decimal(str(quote["grand_total"])),
    )
    session.add(booking)
    session.commit()
    return {"booking": {"booking_id": code, "asset_id": media.asset_code, "customer_id": str(customer_id),
                         "start_date": payload.start_date.isoformat(), "end_date": payload.end_date.isoformat(),
                         "status": booking.status, "hold_expires_at": booking.hold_expires_at.isoformat(),
                         "total_payable": float(booking.total_payable)},
            "pricing": quote, "duration_months": duration_months}


@router.get("/mine")
def list_my_bookings(user=Depends(require_portal_scope("CUSTOMER")), session: Session = Depends(get_db)):
    rows = session.scalars(select(Booking).where(
        Booking.customer_id == int(user["sub"]), Booking.is_deleted.is_(False)
    ).order_by(Booking.created_at.desc()).limit(200)).all()
    return [_booking_payload(session, row) for row in rows]


# Payment verification and the refund flow own these states; a manual change must not skip finance.
MANUAL_TRANSITION_TARGETS = {"In Execution", "Completed", "Cancelled"}


class BookingReviewBody(BaseModel):
    rating: int = Field(ge=1, le=5)
    visibility_rating: int = Field(ge=1, le=5)
    mounting_quality_rating: int = Field(ge=1, le=5)
    title: str = Field(min_length=3, max_length=120)
    comment: str = Field(min_length=10, max_length=2000)


def _booking_payload(session: Session, row: Booking) -> dict:
    asset = session.get(MediaAsset, row.asset_id)
    return {"booking_id": row.booking_code, "asset_id": asset.asset_code if asset else str(row.asset_id),
            "asset_title": asset.title if asset else "Media placement", "customer_id": str(row.customer_id),
            "start_date": row.start_date.isoformat(), "end_date": row.end_date.isoformat(), "status": row.status,
            "hold_expires_at": row.hold_expires_at.isoformat() if row.hold_expires_at else None,
            "total_payable": float(row.total_payable)}


@router.post("/{booking_id}/status")
def transition_booking(
    booking_id: str,
    status: str,
    user=Depends(require_permission("manage:bookings")),
    session: Session = Depends(get_db),
):
    """Move a persisted booking through the allowed lifecycle, recording who changed it."""
    booking = session.scalar(select(Booking).where(Booking.booking_code == booking_id,
                                                   Booking.is_deleted.is_(False)).with_for_update())
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found.")
    if status not in MANUAL_TRANSITION_TARGETS:
        raise HTTPException(status_code=422, detail="Confirmation and refunds follow payment verification and the refund queue. "
                                                    f"Manual changes may set: {', '.join(sorted(MANUAL_TRANSITION_TARGETS))}.")
    try:
        ledger.transition_booking(session, booking, status, int(user["sub"]), f"Manual status change to {status}.")
    except ledger.LedgerError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    session.commit()
    return _booking_payload(session, booking)


@router.post("/{booking_id}/review", status_code=201)
def submit_booking_review(
    booking_id: str,
    payload: BookingReviewBody,
    user=Depends(require_portal_scope("CUSTOMER")),
    session: Session = Depends(get_db),
):
    """A customer reviews their own completed booking once; reviews publish immediately and staff can hide them."""
    booking = session.scalar(select(Booking).where(Booking.booking_code == booking_id, Booking.customer_id == int(user["sub"]),
                                                   Booking.is_deleted.is_(False)))
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found.")
    if booking.status != "Completed":
        raise HTTPException(status_code=409, detail="Reviews open after the campaign is completed.")
    if session.scalar(select(BookingReview.id).where(BookingReview.booking_id == booking.id)) is not None:
        raise HTTPException(status_code=409, detail="This booking has already been reviewed.")
    review = BookingReview(booking_id=booking.id, customer_id=booking.customer_id, asset_id=booking.asset_id,
                           rating=payload.rating, visibility_rating=payload.visibility_rating,
                           mounting_quality_rating=payload.mounting_quality_rating, title=payload.title.strip(),
                           comment=payload.comment.strip(), status="Published")
    session.add(review)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="This booking has already been reviewed.") from None
    session.refresh(review)
    return review_payload(session, review, include_private=True)


def review_payload(session: Session, review: BookingReview, include_private: bool = False) -> dict:
    """Public shape matches the homepage review cards; private fields are for the author, vendor and staff."""
    asset = session.get(MediaAsset, review.asset_id)
    area = session.get(Area, asset.area_id) if asset else None
    customer = session.get(User, review.customer_id)
    first_name = customer.full_name.split()[0] if customer and customer.full_name else "Verified customer"
    data = {"id": str(review.id), "review_id": review.id, "customer_name": first_name,
            "asset_code": asset.asset_code if asset else None, "asset_title": asset.title if asset else "Media placement",
            "area": area.name if area else "", "rating": review.rating, "visibility_rating": review.visibility_rating,
            "mounting_quality_rating": review.mounting_quality_rating, "title": review.title, "comment": review.comment,
            "verified_completed_order": True, "vendor_reply": review.vendor_reply,
            "vendor_replied_at": review.vendor_replied_at.isoformat() if review.vendor_replied_at else None,
            "created_at": review.created_at.isoformat() if review.created_at else None}
    if include_private:
        data.update({"status": review.status, "moderation_note": review.moderation_note})
    return data
