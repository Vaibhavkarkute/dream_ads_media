from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.runtime import kernel
from app.core.dependencies import require_portal_scope

router = APIRouter(prefix="/uploads", tags=["uploads"])


class PresignUploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    size_bytes: int = Field(gt=0, le=10 * 1024 * 1024)
    content_type: str = Field(min_length=3, max_length=128)
    purpose: Literal["artwork", "proof_of_display", "vendor_compliance", "vendor_asset_photo"]


@router.post("/presign")
def create_upload_url(
    payload: PresignUploadRequest,
    user=Depends(require_portal_scope("CUSTOMER", "VENDOR", "STAFF", "ADMIN", require_approved_vendor=False)),
):
    role = str(user.get("role", ""))
    allowed_purposes = {
        "customer": {"artwork"},
        "vendor": {"vendor_compliance", "proof_of_display", "vendor_asset_photo"},
        "installation_staff": {"proof_of_display"},
        "campaign_manager": {"proof_of_display"},
        "inventory_manager": {"vendor_compliance"},
        "vendor_manager": {"vendor_compliance"},
    }
    if role in {"owner", "admin"}:
        pass
    elif payload.purpose not in allowed_purposes.get(role, set()):
        raise HTTPException(status_code=403, detail="Upload purpose is not permitted for this role.")
    try:
        result = kernel.validate_file_upload(payload.filename, payload.size_bytes, payload.content_type)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except RuntimeError:
        raise HTTPException(status_code=503, detail="Object storage is unavailable.")
    if not result.get("available"):
        raise HTTPException(status_code=503, detail="Object storage is not configured for this environment.")
    return {**result, "purpose": payload.purpose, "uploaded_by": user["sub"]}
