"""Account-scoped advertiser profile endpoints."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import require_portal_scope
from app.db import get_db
from app.models.entities import CustomerProfile, Invoice, User
from app.services import ledger_service as ledger

router = APIRouter(prefix="/customer", tags=["customer workspace"])


@router.get("/profile")
def get_customer_profile(
    identity=Depends(require_portal_scope("CUSTOMER")),
    session: Session = Depends(get_db),
):
    account = session.get(User, int(identity["sub"]))
    if account is None or not account.is_active or account.is_deleted:
        raise HTTPException(status_code=401, detail="Customer account is no longer active.")
    profile = session.scalar(select(CustomerProfile).where(
        CustomerProfile.user_id == account.id,
        CustomerProfile.is_deleted.is_(False),
    ))
    return {
        "full_name": account.full_name,
        "email": account.email,
        "company_name": profile.company_name if profile else "",
        "phone_verified": account.is_phone_verified,
        "gstin_on_file": bool(profile and profile.gst_number),
    }


@router.get("/invoices")
def list_customer_invoices(
    identity=Depends(require_portal_scope("CUSTOMER")),
    session: Session = Depends(get_db),
):
    """GST tax invoices issued to this customer, newest first."""
    rows = session.scalars(select(Invoice).where(
        Invoice.customer_id == int(identity["sub"]), Invoice.is_deleted.is_(False),
    ).order_by(Invoice.created_at.desc()).limit(200)).all()
    return [ledger.invoice_summary(session, row) for row in rows]


@router.get("/invoices/{invoice_id}")
def get_customer_invoice(
    invoice_id: int,
    identity=Depends(require_portal_scope("CUSTOMER")),
    session: Session = Depends(get_db),
):
    """Printable tax invoice: supplier and recipient GST details, SAC, place of supply and the tax split."""
    invoice = session.scalar(select(Invoice).where(
        Invoice.id == invoice_id, Invoice.customer_id == int(identity["sub"]), Invoice.is_deleted.is_(False),
    ))
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found.")
    account = session.get(User, invoice.customer_id)
    profile = session.scalar(select(CustomerProfile).where(CustomerProfile.user_id == invoice.customer_id,
                                                           CustomerProfile.is_deleted.is_(False)))
    place = invoice.place_of_supply_state_code or settings.COMPANY_STATE_CODE
    recipient_state = invoice.customer_gstin[:2] if invoice.customer_gstin else place
    billing_address = (profile.billing_address or "").strip() if profile else ""
    notes = []
    if not invoice.supplier_gstin:
        notes.append("Supplier GSTIN is not configured in this environment; set COMPANY_GSTIN before issuing invoices in production.")
    if not invoice.customer_gstin and not billing_address and ledger.money(invoice.total_amount) >= ledger.UNREGISTERED_ADDRESS_THRESHOLD:
        notes.append("Recipient address missing: GST Rule 46(e) requires the address of an unregistered recipient on invoices "
                     "of ₹50,000 or more. Add a billing address to the customer profile.")
    return {
        **ledger.invoice_summary(session, invoice),
        "document_type": "Tax Invoice",
        "place_of_supply": ledger.state_label(place),
        "supplier": {"legal_name": settings.COMPANY_LEGAL_NAME, "gstin": invoice.supplier_gstin,
                     "address": settings.COMPANY_ADDRESS, "state_code": settings.COMPANY_STATE_CODE,
                     "state": ledger.state_label(settings.COMPANY_STATE_CODE)},
        "recipient": {"name": profile.company_name if profile and profile.company_name else (account.full_name if account else ""),
                      "contact": account.full_name if account else "", "email": account.email if account else "",
                      "gstin": invoice.customer_gstin, "billing_address": billing_address or None,
                      "state": ledger.state_label(recipient_state)},
        "description": "Sale of advertising space (outdoor media display)",
        "reverse_charge": False,
        "notes": " ".join(notes) or None,
    }
