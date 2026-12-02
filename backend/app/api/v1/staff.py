"""Role-aware staff workspace summary backed by current user and queue records."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_active_user
from app.core.security import ROLE_PERMISSIONS
from app.db import get_db
from app.models.entities import CampaignOrderRequest, MediaAsset, Role, User, UserRole, VendorProfile

router = APIRouter(prefix="/staff", tags=["staff workspace"])


@router.get("/workspace")
def staff_workspace(user=Depends(get_current_active_user), session: Session = Depends(get_db)):
    scope = user.get("portal_scope")
    if scope not in {"STAFF", "ADMIN"}:
        raise HTTPException(status_code=403, detail="Staff workspace access is required.")
    try:
        user_id = int(user.get("sub", ""))
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid user account.")
    account = session.get(User, user_id)
    if account is None or account.is_deleted or not account.is_active:
        raise HTTPException(status_code=401, detail="Active staff account not found.")
    roles = list(session.scalars(
        select(Role.name).join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user_id, UserRole.is_deleted.is_(False), Role.is_deleted.is_(False))
    ).all())
    role = "owner" if "owner" in roles else str(user.get("role", roles[0] if roles else ""))
    permissions = ROLE_PERMISSIONS.get(role, [])

    queues = []
    if "manage:enquiries" in permissions:
        count = session.scalar(select(func.count(CampaignOrderRequest.id)).where(
            CampaignOrderRequest.status.in_(["REQUEST_RECEIVED", "IN_REVIEW"]), CampaignOrderRequest.is_deleted.is_(False)
        )) or 0
        queues.append({"key": "enquiries", "label": "Campaign request review", "count": count, "scope": "Shared team queue"})
    if "manage:payments" in permissions:
        count = session.scalar(select(func.count(CampaignOrderRequest.id)).where(
            CampaignOrderRequest.payment_status == "PENDING_REVIEW", CampaignOrderRequest.is_deleted.is_(False)
        )) or 0
        queues.append({"key": "payment_review", "label": "Campaign payment verification", "count": count, "scope": "Finance review · cash and bank transfer"})
    if "manage:inventory" in permissions:
        count = session.scalar(select(func.count(MediaAsset.id)).where(
            MediaAsset.verification_status.in_(["Pending Verification", "Under Review"]), MediaAsset.is_demo_data.is_(False), MediaAsset.is_deleted.is_(False)
        )) or 0
        queues.append({"key": "inventory", "label": "Media asset verification", "count": count, "scope": "Shared team queue"})
    if "verify:vendors" in permissions:
        count = session.scalar(select(func.count(VendorProfile.id)).where(
            VendorProfile.verification_status.in_(["Pending Verification", "Under Review"]), VendorProfile.is_deleted.is_(False)
        )) or 0
        queues.append({"key": "vendors", "label": "Vendor verification", "count": count, "scope": "Shared team queue"})

    return {
        "user": {"id": account.id, "name": account.full_name, "email": account.email, "role": role, "roles": roles},
        "permissions": permissions,
        "queues": queues,
        "finance_access": any(p in permissions for p in ("view:financial_summary", "owner:financial_reports", "owner:revenue_all")),
        "note": "Queue totals are shared operational workload, not individually assigned tasks. Personal task assignment is not configured.",
    }
