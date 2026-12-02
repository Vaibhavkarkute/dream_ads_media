"""Public media enquiries with durable owner/vendor follow-up queues."""
import datetime as dt
import secrets
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.runtime import kernel
from app.core.dependencies import require_permission, require_portal_scope
from app.db import get_db
from app.models.entities import Enquiry, MediaAsset, User, VendorProfile
from app.services.pricing_engine import calculate_quotation_pricing
from app.services.notifications import notify_roles

router = APIRouter(prefix="/enquiries", tags=["media enquiries"])

ENQUIRY_OPERATIONS_ROLES = {
    "owner", "sales_manager", "sales_executive", "campaign_manager",
    "customer_support", "vendor_manager", "inventory_manager",
}


class EnquiryBody(BaseModel):
    asset_code: Optional[str] = Field(default=None, min_length=1, max_length=64)
    contact_name: str = Field(min_length=2, max_length=255)
    contact_email: EmailStr
    contact_phone: str = Field(min_length=8, max_length=32)
    company_name: Optional[str] = Field(default=None, max_length=255)
    message: Optional[str] = Field(default=None, max_length=4000)
    start_date: Optional[dt.date] = None
    end_date: Optional[dt.date] = None


def _row(row: Enquiry, creator_name: Optional[str] = None) -> dict:
    return {"id": row.id, "enquiry_code": row.enquiry_code, "asset_code": row.asset_code,
            "contact_name": row.contact_name, "contact_email": row.contact_email,
            "contact_phone": row.contact_phone, "company_name": row.company_name,
            "message": row.message, "status": row.status,
            "start_date": row.requested_start.isoformat() if row.requested_start else None,
            "end_date": row.requested_end.isoformat() if row.requested_end else None,
            "estimate_total_inr": float(row.estimate_total_inr) if row.estimate_total_inr is not None else None,
            "estimate": row.estimate_snapshot, "created_at": row.created_at.isoformat(),
            "source": row.source or "public", "created_by_user_id": row.created_by_user_id,
            "created_by_role": row.created_by_role, "created_by_name": creator_name}


@router.post("", status_code=201)
def create_enquiry(payload: EnquiryBody, session: Session = Depends(get_db)):
    if (payload.start_date is None) != (payload.end_date is None):
        raise HTTPException(status_code=422, detail="Provide both campaign dates, or leave both blank.")
    if payload.start_date and (payload.start_date < dt.date.today() or payload.end_date < payload.start_date):
        raise HTTPException(status_code=422, detail="Campaign dates must be today or later and end after start.")
    if payload.start_date and (payload.end_date - payload.start_date).days > 36 * 30:
        raise HTTPException(status_code=422, detail="Campaign duration cannot exceed 36 months.")
    asset = next((item for item in kernel.filter_inventory() if item['id'] == payload.asset_code), None) if payload.asset_code else None
    if payload.asset_code and asset is None:
        raise HTTPException(status_code=404, detail="This media placement is not listed.")
    estimate = None
    estimate_total = None
    if asset and payload.start_date and payload.end_date:
        months = max(1, (payload.end_date - payload.start_date).days // 30 + bool((payload.end_date - payload.start_date).days % 30))
        quote = calculate_quotation_pricing([{**asset, "duration_months": months}])
        estimate = quote
        estimate_total = Decimal(str(quote['grand_total']))
    record = Enquiry(enquiry_code=f"ENQ-{secrets.token_hex(6).upper()}", asset_code=asset['id'] if asset else None,
                     contact_name=payload.contact_name.strip(), contact_email=str(payload.contact_email).lower(),
                     contact_phone=payload.contact_phone.strip(), company_name=(payload.company_name or '').strip() or None,
                     message=(payload.message or '').strip() or None, requested_start=payload.start_date,
                     requested_end=payload.end_date, estimate_total_inr=estimate_total, estimate_snapshot=estimate,
                     status="New Enquiry", source="public")
    session.add(record)
    notify_roles(session, ENQUIRY_OPERATIONS_ROLES,
                 event_type="customer_enquiry", title="New media enquiry",
                 body=f"{record.enquiry_code}: {record.contact_name} asked about {record.asset_code or 'campaign planning'}. Follow up from the staff sales queue.")
    session.commit()
    session.refresh(record)
    return _row(record)


@router.post("/manual", status_code=201)
def create_manual_enquiry(payload: EnquiryBody, user=Depends(require_permission("manage:enquiries")),
                          session: Session = Depends(get_db)):
    """Create a sales-desk lead and persist the authenticated staff attribution."""
    if (payload.start_date is None) != (payload.end_date is None):
        raise HTTPException(status_code=422, detail="Provide both campaign dates, or leave both blank.")
    if payload.start_date and (payload.start_date < dt.date.today() or payload.end_date < payload.start_date):
        raise HTTPException(status_code=422, detail="Campaign dates must be today or later and end after start.")
    asset = next((item for item in kernel.filter_inventory() if item['id'] == payload.asset_code), None) if payload.asset_code else None
    if payload.asset_code and asset is None:
        raise HTTPException(status_code=404, detail="This media placement is not listed.")
    try:
        creator_id = int(user.get("sub", ""))
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid staff account.")
    creator = session.get(User, creator_id)
    if creator is None or creator.is_deleted or not creator.is_active:
        raise HTTPException(status_code=401, detail="Active staff account not found.")
    estimate = None
    estimate_total = None
    if asset and payload.start_date and payload.end_date:
        days = (payload.end_date - payload.start_date).days
        months = max(1, (days + 29) // 30)
        estimate = calculate_quotation_pricing([{**asset, "duration_months": months}])
        estimate_total = Decimal(str(estimate['grand_total']))
    record = Enquiry(
        enquiry_code=f"ENQ-{secrets.token_hex(6).upper()}", asset_code=asset['id'] if asset else None,
        contact_name=payload.contact_name.strip(), contact_email=str(payload.contact_email).lower(),
        contact_phone=payload.contact_phone.strip(), company_name=(payload.company_name or '').strip() or None,
        message=(payload.message or '').strip() or None, requested_start=payload.start_date,
        requested_end=payload.end_date, estimate_total_inr=estimate_total, estimate_snapshot=estimate,
        status="New Enquiry", source="staff_manual", created_by_user_id=creator.id,
        created_by_role=str(user.get("role", "staff")),
    )
    session.add(record)
    notify_roles(session, {"owner", "sales_manager"}, event_type="staff_enquiry",
                 title="Staff entered a new sales enquiry",
                 body=f"{record.enquiry_code} entered by {creator.full_name} ({record.created_by_role}); follow up in the owner enquiry queue.")
    session.commit()
    session.refresh(record)
    return _row(record, creator.full_name)


@router.get("")
def list_enquiries(user=Depends(require_permission("manage:enquiries")), session: Session = Depends(get_db),
                   status: Optional[str] = Query(default=None, max_length=32), limit: int = Query(default=100, ge=1, le=250)):
    query = select(Enquiry).where(Enquiry.is_deleted.is_(False)).order_by(Enquiry.created_at.desc()).limit(limit)
    if status:
        query = query.where(Enquiry.status == status)
    rows = session.scalars(query).all()
    creator_ids = {row.created_by_user_id for row in rows if row.created_by_user_id}
    creators = {account.id: account.full_name for account in session.scalars(select(User).where(User.id.in_(creator_ids))).all()} if creator_ids else {}
    return [_row(row, creators.get(row.created_by_user_id)) for row in rows]


@router.get("/vendor")
def list_vendor_enquiries(user=Depends(require_portal_scope("VENDOR")), session: Session = Depends(get_db)):
    profile = session.scalar(select(VendorProfile).where(VendorProfile.user_id == int(user['sub']), VendorProfile.is_deleted.is_(False)))
    if profile is None:
        raise HTTPException(status_code=403, detail="Vendor profile not found.")
    codes = session.scalars(select(MediaAsset.asset_code).where(MediaAsset.vendor_id == profile.id, MediaAsset.is_deleted.is_(False))).all()
    if not codes:
        return []
    rows = session.scalars(select(Enquiry).where(Enquiry.asset_code.in_(codes), Enquiry.is_deleted.is_(False)).order_by(Enquiry.created_at.desc()).limit(250)).all()
    return [_row(row) for row in rows]


class EnquiryStatus(BaseModel):
    status: str = Field(pattern="^(New Enquiry|Contacted|Quoted|Won|Lost|Closed)$")


@router.patch("/{enquiry_id}")
def update_enquiry(enquiry_id: int, payload: EnquiryStatus,
                   user=Depends(require_permission("manage:enquiries")), session: Session = Depends(get_db)):
    enquiry = session.get(Enquiry, enquiry_id)
    if enquiry is None or enquiry.is_deleted:
        raise HTTPException(status_code=404, detail="Enquiry not found.")
    enquiry.status = payload.status
    session.commit()
    return {"id": enquiry.id, "enquiry_code": enquiry.enquiry_code, "status": enquiry.status}
