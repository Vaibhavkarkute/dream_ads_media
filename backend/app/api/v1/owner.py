import csv
import datetime
import io

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.runtime import kernel
from app.api.metrics import get_monitoring_snapshot
from app.core.dependencies import get_current_active_user, require_permission
from app.core.security import check_permission
from app.db import get_db
from app.core.config import settings
from app.models.entities import (
    Area, AuditLog, Booking, BookingReview, CampaignExecution, CustomerProfile, Enquiry, Invoice, MediaAsset, MediaCategory,
    MediaPricing, ProofOfDisplay, Refund, SalesBanner, User, VendorProfile,
)
from app.services import ledger_service as ledger
from app.services.dashboard_service import get_owner_dashboard_snapshot
from app.services.media_storage import private_media_url
from app.services.notifications import notify_user

router = APIRouter(prefix="/owner", tags=["owner"])


def _require_business_dashboard_access(user=Depends(get_current_active_user)):
    role = str(user.get("role", ""))
    if not (check_permission(role, "owner:dashboard") or check_permission(role, "view:financial_summary")):
        raise HTTPException(status_code=403, detail="Business dashboard access is required.")
    return user


class VendorDecision(BaseModel):
    decision: str = Field(pattern="^(Approved|Rejected|Under Review)$")


class AssetDecision(BaseModel):
    decision: str = Field(pattern="^(Approved|Rejected|Under Review|Suspended)$")
    reason: str = Field(default="", max_length=500)


@router.get("/vendors/pending")
def pending_vendors(user=Depends(require_permission("verify:vendors")), session: Session = Depends(get_db)):
    rows = session.scalars(select(VendorProfile).where(
        VendorProfile.verification_status.in_(["Pending Verification", "Under Review"]),
        VendorProfile.is_deleted.is_(False),
    ).order_by(VendorProfile.created_at.asc())).all()
    return [{"user_id": row.user_id, "business_name": row.business_name, "permit": row.pmc_license_no,
             "status": row.verification_status, "created_at": row.created_at.isoformat()} for row in rows]


@router.patch("/vendors/{user_id}/decision")
def decide_vendor(user_id: int, payload: VendorDecision,
                  user=Depends(require_permission("verify:vendors")), session: Session = Depends(get_db)):
    profile = session.scalar(select(VendorProfile).where(VendorProfile.user_id == user_id, VendorProfile.is_deleted.is_(False)).with_for_update())
    if profile is None:
        raise HTTPException(status_code=404, detail="Vendor application not found.")
    profile.verification_status = payload.decision
    session.commit()
    return {"user_id": user_id, "status": profile.verification_status}


@router.get("/media-assets/pending")
def pending_media_assets(user=Depends(require_permission("manage:inventory")), session: Session = Depends(get_db)):
    rows = session.scalars(select(MediaAsset).where(
        MediaAsset.verification_status.in_(["Pending Verification", "Under Review"]),
        MediaAsset.is_demo_data.is_(False), MediaAsset.is_deleted.is_(False),
    ).order_by(MediaAsset.created_at.asc())).all()
    result = []
    for asset in rows:
        area = session.get(Area, asset.area_id)
        category = session.get(MediaCategory, asset.category_id)
        pricing = session.scalar(select(MediaPricing).where(MediaPricing.asset_id == asset.id, MediaPricing.is_deleted.is_(False)))
        vendor = session.scalar(select(VendorProfile).where(VendorProfile.id == asset.vendor_id))
        result.append({
            "id": asset.id, "asset_code": asset.asset_code, "title": asset.title,
            "area": area.name if area else "Unknown area", "format_type": asset.format_type,
            "category": category.name if category else "Media", "width_ft": asset.width_ft,
            "height_ft": asset.height_ft, "monthly_rate_inr": float(pricing.display_cost_monthly) if pricing else None,
            "latitude": asset.latitude, "longitude": asset.longitude,
            "vendor_name": vendor.business_name if vendor else "Unknown vendor",
            "status": asset.verification_status, "created_at": asset.created_at.isoformat(),
        })
    return result


@router.patch("/media-assets/{asset_id}/decision")
def decide_media_asset(asset_id: int, payload: AssetDecision,
                       user=Depends(require_permission("manage:inventory")), session: Session = Depends(get_db)):
    asset = session.scalar(select(MediaAsset).where(
        MediaAsset.id == asset_id, MediaAsset.is_demo_data.is_(False), MediaAsset.is_deleted.is_(False)
    ).with_for_update())
    if asset is None:
        raise HTTPException(status_code=404, detail="Submitted media asset not found.")
    asset.verification_status = payload.decision
    if payload.reason.strip():
        asset.remark = (f"{asset.remark or ''} Admin review: {payload.reason.strip()}").strip()
    session.commit()
    return {"id": asset.id, "asset_code": asset.asset_code, "verification_status": asset.verification_status}


@router.get("/dashboard")
def owner_dashboard(
    period: str = Query(default="month", pattern="^(week|month|quarter|year|all)$"),
    user=Depends(_require_business_dashboard_access),
    session: Session = Depends(get_db),
):
    """Return persisted finance/booking totals; fixture inventory is reported separately."""
    return get_owner_dashboard_snapshot(session, kernel.inventory, kernel, period)


@router.get("/monitoring")
def owner_monitoring(user=Depends(require_permission("owner:dashboard"))):
    """Operational health and process-local traffic metrics for authorized owners."""
    return get_monitoring_snapshot()


@router.get("/area-sales")
def get_area_wise_sales(
    period: str = Query(default="month", pattern="^(week|month|quarter|year)$"),
    user=Depends(get_current_active_user),
    session: Session = Depends(get_db),
):
    if not (
        check_permission(user.get("role", ""), "owner:financial_reports")
        or check_permission(user.get("role", ""), "view:financial_summary")
    ):
        raise HTTPException(status_code=403, detail="Financial reporting access required.")
    snapshot = get_owner_dashboard_snapshot(session, kernel.inventory, kernel, period)
    return {"period": period, "period_summary": snapshot["sales"], "area_breakdown": snapshot["area_sales"], "expiry_notifications": kernel.analytics_service.get_expiry_notifications()}


@router.get("/sales-banners")
def owner_sales_banners(user=Depends(_require_business_dashboard_access), session: Session = Depends(get_db)):
    rows = session.scalars(select(SalesBanner).where(SalesBanner.is_deleted.is_(False)).order_by(SalesBanner.created_at.desc())).all()
    return [{"id": row.id, "title": row.title, "location": row.location, "image_url": row.image_url,
             "target_url": row.target_url, "placement": row.placement, "status": row.status,
             "starts_at": row.starts_at.isoformat() if row.starts_at else None,
             "ends_at": row.ends_at.isoformat() if row.ends_at else None} for row in rows]


@router.get("/enquiries")
def owner_enquiries(user=Depends(require_permission("manage:enquiries")), session: Session = Depends(get_db)):
    rows = session.scalars(select(Enquiry).where(Enquiry.is_deleted.is_(False)).order_by(Enquiry.created_at.desc()).limit(250)).all()
    creator_ids = {row.created_by_user_id for row in rows if row.created_by_user_id}
    creators = {account.id: account.full_name for account in session.scalars(select(User).where(User.id.in_(creator_ids))).all()} if creator_ids else {}
    return [{"id": row.id, "enquiry_code": row.enquiry_code, "asset_code": row.asset_code,
             "contact_name": row.contact_name, "contact_email": row.contact_email,
             "contact_phone": row.contact_phone, "company_name": row.company_name, "message": row.message,
             "status": row.status, "estimate_total_inr": float(row.estimate_total_inr) if row.estimate_total_inr is not None else None,
             "created_at": row.created_at.isoformat(), "source": row.source or "public",
             "created_by_user_id": row.created_by_user_id, "created_by_role": row.created_by_role,
             "created_by_name": creators.get(row.created_by_user_id)} for row in rows]


GST_REGISTER_COLUMNS = [
    "document_type", "document_number", "document_date", "financial_year", "linked_invoice", "campaign_order_id",
    "recipient_name", "recipient_gstin", "place_of_supply_state_code", "supply_type", "sac_code",
    "taxable_value_inr", "cgst_inr", "sgst_inr", "igst_inr", "total_inr",
]


@router.get("/gst-register.csv")
def export_gst_register(
    from_date: datetime.date = Query(...),
    to_date: datetime.date = Query(...),
    user=Depends(require_permission("manage:invoices")),
    session: Session = Depends(get_db),
):
    """Tax invoices and credit notes for a period, in the column order GSTR-1 preparation needs (B2B/B2C, POS, SAC)."""
    if to_date < from_date or (to_date - from_date).days > 400:
        raise HTTPException(status_code=422, detail="Choose a period of at most 400 days with to_date on or after from_date.")
    start = datetime.datetime.combine(from_date, datetime.time.min)
    end = datetime.datetime.combine(to_date, datetime.time.max)
    customers: dict[int, str] = {}

    def recipient(customer_id: int) -> str:
        if customer_id not in customers:
            profile = session.scalar(select(CustomerProfile).where(CustomerProfile.user_id == customer_id))
            account = session.get(User, customer_id)
            customers[customer_id] = (profile.company_name if profile and profile.company_name else (account.full_name if account else ""))
        return customers[customer_id]

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(GST_REGISTER_COLUMNS)
    invoices = session.scalars(select(Invoice).where(Invoice.created_at >= start, Invoice.created_at <= end,
                                                     Invoice.is_deleted.is_(False)).order_by(Invoice.created_at.asc(), Invoice.id.asc())).all()
    for row in invoices:
        writer.writerow(["Tax Invoice", row.invoice_number, row.created_at.date().isoformat(), row.financial_year or "", "",
                         row.campaign_order_id or "", recipient(row.customer_id), row.customer_gstin or "",
                         row.place_of_supply_state_code or "", ledger.supply_type(row.place_of_supply_state_code), "998366",
                         f"{row.taxable_amount:.2f}", f"{row.cgst_amount:.2f}", f"{row.sgst_amount:.2f}",
                         f"{(row.igst_amount or 0):.2f}", f"{row.total_amount:.2f}"])
    refunds = session.scalars(select(Refund).where(Refund.status == "Processed", Refund.processed_at >= start,
                                                   Refund.processed_at <= end, Refund.is_deleted.is_(False))
                              .order_by(Refund.processed_at.asc(), Refund.id.asc())).all()
    for refund in refunds:
        invoice = session.scalar(select(Invoice).where(Invoice.payment_id == refund.payment_id))
        place = invoice.place_of_supply_state_code if invoice else settings.COMPANY_STATE_CODE
        split = ledger.split_inclusive_amount(refund.amount_inr, settings.GST_TAX_RATE, place)
        customer_id = invoice.customer_id if invoice else None
        writer.writerow(["Credit Note", refund.credit_note_number or "", refund.processed_at.date().isoformat(),
                         ledger.financial_year(refund.processed_at.date())[0], invoice.invoice_number if invoice else "",
                         refund.campaign_order_id or "", recipient(customer_id) if customer_id else "",
                         invoice.customer_gstin if invoice and invoice.customer_gstin else "", place or "",
                         ledger.supply_type(place), "998366", f"-{split['taxable']:.2f}", f"-{split['cgst']:.2f}",
                         f"-{split['sgst']:.2f}", f"-{split['igst']:.2f}", f"-{split['total']:.2f}"])
    filename = f"gst-register-{from_date.isoformat()}-to-{to_date.isoformat()}.csv"
    return Response(content=buffer.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


class ProofDecision(BaseModel):
    decision: str = Field(pattern="^(APPROVED|REJECTED)$")
    note: str = Field(default="", max_length=1000)


@router.get("/proofs")
def pending_proofs(user=Depends(require_permission("verify:execution")), session: Session = Depends(get_db)):
    """Proof-of-display uploads waiting for staff verification, oldest first."""
    rows = session.execute(
        select(ProofOfDisplay, CampaignExecution, Booking, MediaAsset, VendorProfile)
        .join(CampaignExecution, CampaignExecution.id == ProofOfDisplay.execution_id)
        .join(Booking, Booking.id == CampaignExecution.booking_id)
        .join(MediaAsset, MediaAsset.id == Booking.asset_id)
        .join(VendorProfile, VendorProfile.id == CampaignExecution.vendor_id)
        .where(ProofOfDisplay.admin_approved.is_(False), ProofOfDisplay.is_deleted.is_(False))
        .order_by(ProofOfDisplay.captured_at.asc()).limit(200)
    ).all()
    return [{"proof_id": proof.id, "booking_code": booking.booking_code, "asset_code": asset.asset_code,
             "placement": asset.title, "vendor": vendor.business_name, "execution_status": execution.execution_status,
             "campaign_period": {"start": booking.start_date.isoformat(), "end": booking.end_date.isoformat()},
             "photo_url": private_media_url(proof.photo_s3_url), "gps": {"lat": proof.gps_lat, "lng": proof.gps_lng},
             "captured_at": proof.captured_at.isoformat()} for proof, execution, booking, asset, vendor in rows]


@router.patch("/proofs/{proof_id}/decision")
def decide_proof(proof_id: int, payload: ProofDecision, user=Depends(require_permission("verify:execution")),
                 session: Session = Depends(get_db)):
    proof = session.scalar(select(ProofOfDisplay).where(ProofOfDisplay.id == proof_id,
                                                        ProofOfDisplay.is_deleted.is_(False)).with_for_update())
    if proof is None:
        raise HTTPException(status_code=404, detail="Proof not found.")
    if proof.admin_approved:
        raise HTTPException(status_code=409, detail="This proof was already approved.")
    execution = session.get(CampaignExecution, proof.execution_id, with_for_update=True)
    booking = session.get(Booking, execution.booking_id)
    vendor = session.get(VendorProfile, execution.vendor_id)
    now = datetime.datetime.utcnow()
    if payload.decision == "APPROVED":
        proof.admin_approved = True
        execution.execution_status = "Admin Verified"
        execution.verified_by_admin_id = int(user["sub"])
        execution.verified_at = now
        message = f"Proof for {booking.booking_code} was verified."
    else:
        if not payload.note.strip():
            raise HTTPException(status_code=422, detail="Tell the vendor what to fix when rejecting a proof.")
        proof.is_deleted = True  # the vendor uploads a replacement; the rejected file stays in object storage for audit
        execution.execution_status = "Mounted"
        message = f"Proof for {booking.booking_code} was rejected: {payload.note.strip()}"
    if vendor is not None:
        notify_user(session, vendor.user_id, event_type="proof_review", title="Proof of display reviewed", body=message)
    session.add(AuditLog(actor_user_id=int(user["sub"]), actor_role=str(user.get("role", "")), action=f"proof.{payload.decision.lower()}",
                         entity_type="proof_of_display", entity_id=str(proof.id), metadata_json=None))
    session.commit()
    return {"proof_id": proof.id, "booking_code": booking.booking_code, "decision": payload.decision,
            "execution_status": execution.execution_status}


class ReviewModeration(BaseModel):
    status: str = Field(pattern="^(Published|Hidden)$")
    note: str = Field(default="", max_length=1000)


@router.get("/reviews")
def moderation_queue(user=Depends(require_permission("moderate:reviews")), session: Session = Depends(get_db)):
    from app.api.v1.bookings import review_payload

    rows = session.scalars(select(BookingReview).where(BookingReview.is_deleted.is_(False))
                           .order_by(BookingReview.created_at.desc()).limit(200)).all()
    return [review_payload(session, row, include_private=True) for row in rows]


@router.patch("/reviews/{review_id}")
def moderate_review(review_id: int, payload: ReviewModeration, user=Depends(require_permission("moderate:reviews")),
                    session: Session = Depends(get_db)):
    from app.api.v1.bookings import review_payload

    review = session.scalar(select(BookingReview).where(BookingReview.id == review_id,
                                                        BookingReview.is_deleted.is_(False)).with_for_update())
    if review is None:
        raise HTTPException(status_code=404, detail="Review not found.")
    if payload.status == "Hidden" and not payload.note.strip():
        raise HTTPException(status_code=422, detail="Record why a review is hidden.")
    review.status = payload.status
    review.moderation_note = payload.note.strip() or None
    review.moderated_by_user_id = int(user["sub"])
    session.add(AuditLog(actor_user_id=int(user["sub"]), actor_role=str(user.get("role", "")), action=f"review.{payload.status.lower()}",
                         entity_type="booking_reviews", entity_id=str(review.id), metadata_json=None))
    session.commit()
    return review_payload(session, review, include_private=True)
