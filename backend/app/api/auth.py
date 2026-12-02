"""Persistent portal authentication with hashed one-time challenges and rotating sessions."""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import re
import secrets
from typing import Literal, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_jwt_token, hash_password, verify_password
from app.db import get_db
from app.services.gst_billing_service import normalize_gstin
from app.models.entities import (
    CustomerProfile,
    OTPVerification,
    RefreshToken,
    Role,
    User,
    UserRole,
    UserSession,
    VendorProfile,
)

router = APIRouter(prefix="/auth", tags=["authentication"])
ADMIN_ROLES = {
    "owner", "sales_manager", "sales_executive", "finance_manager", "accounts_executive",
    "inventory_manager", "led_operations_manager", "vendor_manager", "campaign_manager",
    "installation_staff", "customer_support", "developer",
}


class LoginRequest(BaseModel):
    portal: Literal["customer", "vendor", "admin"]
    email: EmailStr
    password: str = Field(min_length=8, max_length=256)
    two_factor_pin: Optional[str] = Field(default=None, min_length=6, max_length=6, pattern=r"^[0-9]{6}$")
    requested_staff_role: Optional[Literal["staff", "owner", "developer"]] = None


class RegisterRequest(BaseModel):
    portal: Literal["customer", "vendor"]
    email: EmailStr
    password: str = Field(min_length=12, max_length=256)
    full_name: str = Field(min_length=2, max_length=255)
    company: str = Field(min_length=2, max_length=255)
    phone: str = Field(min_length=9, max_length=16, pattern=r"^\+[1-9][0-9]{7,14}$")
    gstin: str = Field(default="", max_length=32)
    pmc_license: str = Field(default="", max_length=128)

    @field_validator("gstin")
    @classmethod
    def validate_gstin(cls, value: str) -> str:
        return normalize_gstin(value)


class OTPRequest(BaseModel):
    portal: Literal["customer", "vendor", "admin"]
    email: EmailStr
    purpose: Literal["login", "registration", "password_reset"] = "login"


class OTPVerifyRequest(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6, pattern=r"^[0-9]{6}$")
    purpose: Literal["registration", "password_reset"]
    new_password: Optional[str] = Field(default=None, min_length=12, max_length=256)


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


def _secret() -> bytes:
    value = settings.OTP_SIGNING_SECRET or settings.JWT_SECRET_KEY
    return value.encode("utf-8")


def _destination_hash(phone: str) -> str:
    return hmac.new(_secret(), phone.encode("utf-8"), hashlib.sha256).hexdigest()


def _code_hash(code: str, destination_hash: str, purpose: str) -> str:
    data = f"{purpose}:{destination_hash}:{code}".encode("utf-8")
    return hmac.new(_secret(), data, hashlib.sha256).hexdigest()


def _roles_for_user(session: Session, user_id: int) -> list[str]:
    return list(session.scalars(
        select(Role.name)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user_id, UserRole.is_deleted.is_(False), Role.is_deleted.is_(False))
    ).all())


def _scope_for(portal: str, role: str) -> str:
    if portal == "admin":
        return "ADMIN" if role == "owner" else "STAFF"
    return {"customer": "CUSTOMER", "vendor": "VENDOR"}[portal]


def _issue_tokens(session: Session, user: User, role: str, scope: str, kyc_status: Optional[str] = None) -> dict:
    access = create_jwt_token(str(user.id), role, "access", portal_scope=scope, kyc_status=kyc_status)
    refresh = create_jwt_token(str(user.id), role, "refresh", portal_scope=scope, kyc_status=kyc_status)
    from app.core.security import decode_jwt_token

    access_claims = decode_jwt_token(access, expected_type="access")
    refresh_claims = decode_jwt_token(refresh, expected_type="refresh")
    access_exp = dt.datetime.fromtimestamp(access_claims["exp"], tz=dt.timezone.utc).replace(tzinfo=None)
    refresh_exp = dt.datetime.fromtimestamp(refresh_claims["exp"], tz=dt.timezone.utc).replace(tzinfo=None)
    session_id = access_claims["jti"]
    session.add(UserSession(session_id=session_id, user_id=user.id, portal_scope=scope, expires_at=refresh_exp))
    session.flush()
    session.add(RefreshToken(
        session_id=session_id,
        token_hash=hashlib.sha256(refresh.encode("utf-8")).hexdigest(),
        expires_at=refresh_exp,
    ))
    return {"access_token": access, "refresh_token": refresh, "expires_in": max(0, int((access_exp - _now()).total_seconds()))}


def _send_code(session: Session, user: User, purpose: str) -> Optional[str]:
    now = _now()
    if not user.phone:
        raise HTTPException(status_code=422, detail="A verified mobile number is required for one-time codes.")
    # Serialize requests for the same account so a resend has one unambiguous
    # current challenge, including when two clicks arrive at nearly the same time.
    session.execute(select(User.id).where(User.id == user.id).with_for_update()).scalar_one()
    destination_hash = _destination_hash(user.phone)
    recent_count = session.scalar(select(func.count(OTPVerification.id)).where(
        OTPVerification.destination_hash == destination_hash,
        OTPVerification.purpose == purpose,
        OTPVerification.created_at >= now - dt.timedelta(minutes=10),
        OTPVerification.is_deleted.is_(False),
    )) or 0
    if recent_count >= 3:
        raise HTTPException(status_code=429, detail="Too many code requests. Try again in a few minutes.")

    session.execute(
        update(OTPVerification)
        .where(
            OTPVerification.user_id == user.id,
            OTPVerification.destination_hash == destination_hash,
            OTPVerification.purpose == purpose,
            OTPVerification.consumed_at.is_(None),
            OTPVerification.is_deleted.is_(False),
        )
        .values(consumed_at=now)
    )

    code = f"{secrets.randbelow(1_000_000):06d}"
    session.add(OTPVerification(
        user_id=user.id,
        destination_hash=destination_hash,
        purpose=purpose,
        code_hash=_code_hash(code, destination_hash, purpose),
        expires_at=now + dt.timedelta(minutes=5),
        attempts=0,
    ))
    session.flush()

    if settings.DEV_OTP_ECHO and settings.APP_ENV.lower() not in {"production", "prod"}:
        return code
    if not (settings.WHATSAPP_ACCESS_TOKEN and settings.WHATSAPP_PHONE_NUMBER_ID and settings.WHATSAPP_OTP_TEMPLATE):
        raise HTTPException(status_code=503, detail="One-time code delivery is not configured.")
    endpoint = f"{settings.WHATSAPP_API_URL.rstrip('/')}/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": user.phone.lstrip("+"),
        "type": "template",
        "template": {
            "name": settings.WHATSAPP_OTP_TEMPLATE,
            "language": {"code": "en"},
            "components": [{"type": "body", "parameters": [{"type": "text", "text": code}]}],
        },
    }
    try:
        response = httpx.post(endpoint, headers={"Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}"}, json=payload, timeout=8.0)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail="One-time code delivery failed. Try again later.") from exc
    return None


def _verify_code(session: Session, user: User, code: str, purpose: str) -> None:
    if not user.phone:
        raise HTTPException(status_code=401, detail="Invalid or expired verification code.")
    now = _now()
    destination_hash = _destination_hash(user.phone)
    bypass_code = settings.DEV_OTP_BYPASS_CODE
    if (
        settings.APP_ENV.lower() in {"development", "dev", "local"}
        and re.fullmatch(r"[0-9]{6}", bypass_code or "")
        and hmac.compare_digest(code, bypass_code)
    ):
        # A temporary local-only code keeps onboarding testable when WhatsApp
        # delivery is unavailable. Production always follows the normal OTP path.
        session.execute(
            update(OTPVerification)
            .where(
                OTPVerification.user_id == user.id,
                OTPVerification.destination_hash == destination_hash,
                OTPVerification.purpose == purpose,
                OTPVerification.consumed_at.is_(None),
                OTPVerification.is_deleted.is_(False),
            )
            .values(consumed_at=now)
        )
        session.flush()
        return
    challenge = session.scalar(
        select(OTPVerification)
        .where(
            OTPVerification.user_id == user.id,
            OTPVerification.destination_hash == destination_hash,
            OTPVerification.purpose == purpose,
            OTPVerification.consumed_at.is_(None),
            OTPVerification.is_deleted.is_(False),
        )
        .order_by(OTPVerification.created_at.desc(), OTPVerification.id.desc())
        .with_for_update()
    )
    if challenge is None or challenge.expires_at <= now or challenge.attempts >= 5:
        raise HTTPException(status_code=401, detail="Invalid or expired verification code.")
    expected = _code_hash(code, destination_hash, purpose)
    if not hmac.compare_digest(challenge.code_hash, expected):
        challenge.attempts += 1
        session.commit()
        raise HTTPException(status_code=401, detail="Invalid or expired verification code.")
    challenge.consumed_at = now
    session.flush()


@router.post("/login")
def login(payload: LoginRequest, session: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    user = session.scalar(select(User).where(User.email == email, User.is_deleted.is_(False)).with_for_update())
    now = dt.datetime.utcnow()
    if user is not None and user.locked_until is not None and user.locked_until > now:
        retry_after = max(1, int((user.locked_until - now).total_seconds()))
        raise HTTPException(status_code=429, detail="Too many failed sign-in attempts. Try again later or reset your password.",
                            headers={"Retry-After": str(retry_after)})
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        if user is not None:
            # Count failures per account; reaching the limit locks password sign-in for LOGIN_LOCKOUT_MINUTES.
            user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
            if user.failed_login_attempts >= settings.LOGIN_MAX_FAILED_ATTEMPTS:
                user.locked_until = now + dt.timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
                user.failed_login_attempts = 0
            session.commit()
        raise HTTPException(status_code=401, detail="Invalid credentials or access policy.")
    if user.failed_login_attempts or user.locked_until:
        # The password was right: clear the counter now, even if a portal or OTP check below refuses the sign-in.
        user.failed_login_attempts = 0
        user.locked_until = None
        session.commit()
    roles = _roles_for_user(session, user.id)
    allowed = (
        "customer" in roles if payload.portal == "customer"
        else "vendor" in roles if payload.portal == "vendor"
        else bool(set(roles) & ADMIN_ROLES)
    )
    if not allowed:
        raise HTTPException(status_code=403, detail="This account cannot access the selected portal.")
    if payload.portal == "admin" and payload.requested_staff_role == "owner" and "owner" not in roles:
        raise HTTPException(status_code=403, detail="This account does not have owner access. Choose Staff or contact the owner administrator.")
    if payload.portal == "admin" and payload.requested_staff_role == "staff" and not (set(roles) & (ADMIN_ROLES - {"owner"})):
        raise HTTPException(status_code=403, detail="This account does not have staff access. Choose Owner if this is the owner account.")
    if payload.portal == "admin" and payload.requested_staff_role == "developer" and "developer" not in roles:
        raise HTTPException(status_code=403, detail="This account does not have developer access. Choose Developer or contact the owner administrator.")
    if payload.portal in {"customer", "vendor"} and not user.is_phone_verified:
        raise HTTPException(status_code=403, detail="Verify the mobile number before signing in.")
    if payload.portal == "vendor":
        profile = session.scalar(select(VendorProfile).where(VendorProfile.user_id == user.id, VendorProfile.is_deleted.is_(False)))
        if profile is None or profile.verification_status != "Approved":
            raise HTTPException(status_code=403, detail="Vendor access is pending compliance approval.")

    if payload.portal == "admin" and payload.requested_staff_role in {"owner", "developer"}:
        role = payload.requested_staff_role
    else:
        role = next((item for item in roles if item in ADMIN_ROLES), roles[0])
    if payload.portal == "admin":
        if not payload.two_factor_pin:
            raise HTTPException(status_code=401, detail="Request and enter the six-digit authenticator code.")
        _verify_code(session, user, payload.two_factor_pin, "login")
    kyc_status = None
    if payload.portal == "vendor":
        vendor_profile = session.scalar(select(VendorProfile).where(VendorProfile.user_id == user.id))
        kyc_status = "APPROVED" if vendor_profile and vendor_profile.verification_status == "Approved" else "PENDING_APPROVAL"
    scope = _scope_for(payload.portal, role)
    tokens = _issue_tokens(session, user, role, scope, kyc_status)
    session.commit()
    return {
        **tokens,
        "user_id": str(user.id),
        "email": user.email,
        "full_name": user.full_name,
        "role": role,
        "portal": payload.portal,
        "portal_scope": scope,
        "kyc_status": kyc_status,
    }


@router.post("/register", status_code=202)
def register(payload: RegisterRequest, session: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    if payload.portal == "vendor" and not payload.pmc_license.strip():
        raise HTTPException(status_code=422, detail="A municipal media permit reference is required.")
    if session.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(status_code=409, detail="An account already exists for this email.")
    role = session.scalar(select(Role).where(Role.name == payload.portal, Role.is_deleted.is_(False)))
    if role is None:
        role = Role(name=payload.portal, description=f"{payload.portal.title()} portal role")
        session.add(role)
        session.flush()
    user = User(email=email, password_hash=hash_password(payload.password), full_name=payload.full_name.strip(), phone=payload.phone, is_active=True)
    session.add(user)
    session.flush()
    session.add(UserRole(user_id=user.id, role_id=role.id))
    if payload.portal == "customer":
        session.add(CustomerProfile(user_id=user.id, company_name=payload.company.strip(), gst_number=payload.gstin.strip() or None))
    else:
        session.add(VendorProfile(
            user_id=user.id,
            business_name=payload.company.strip(),
            gst_number=payload.gstin.strip() or None,
            pmc_license_no=payload.pmc_license.strip(),
            verification_status="Pending Verification",
        ))
    try:
        debug_code = _send_code(session, user, "registration")
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="An account already exists for this email.") from exc
    except Exception:
        session.rollback()
        raise
    result = {"user_id": str(user.id), "portal": payload.portal, "verification_required": True, "kyc_status": "PENDING_APPROVAL" if payload.portal == "vendor" else None}
    if debug_code:
        result["debug_code"] = debug_code
    return result


@router.post("/otp/request", status_code=202)
def request_otp(payload: OTPRequest, session: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    user = session.scalar(select(User).where(User.email == email, User.is_deleted.is_(False)))
    result = {"message": "If the account can receive a code, instructions have been sent."}
    if user is None or not user.is_active:
        return result
    roles = _roles_for_user(session, user.id)
    valid_portal = (
        (payload.portal == "customer" and "customer" in roles)
        or (payload.portal == "vendor" and "vendor" in roles)
        or (payload.portal == "admin" and bool(set(roles) & ADMIN_ROLES))
    )
    valid_purpose = payload.purpose == "password_reset" or (payload.purpose == "registration" and not user.is_phone_verified) or (payload.purpose == "login" and payload.portal == "admin")
    if not valid_portal or not valid_purpose:
        return result
    debug_code = _send_code(session, user, payload.purpose)
    session.commit()
    if debug_code:
        result["debug_code"] = debug_code
    return result


@router.post("/otp/verify")
def verify_otp(payload: OTPVerifyRequest, session: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    user = session.scalar(select(User).where(User.email == email, User.is_deleted.is_(False)))
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid or expired verification code.")
    _verify_code(session, user, payload.code, payload.purpose)
    if payload.purpose == "password_reset":
        if not payload.new_password:
            raise HTTPException(status_code=422, detail="A new password is required to complete recovery.")
        user.password_hash = hash_password(payload.new_password)
        session.commit()
        return {"verified": True, "password_reset": True}
    user.is_phone_verified = True
    roles = _roles_for_user(session, user.id)
    if "vendor" in roles:
        session.commit()
        return {"verified": True, "portal": "vendor", "kyc_status": "PENDING_APPROVAL"}
    tokens = _issue_tokens(session, user, "customer", "CUSTOMER")
    session.commit()
    return {**tokens, "verified": True, "portal": "customer", "user_id": str(user.id), "role": "customer", "portal_scope": "CUSTOMER"}


@router.post("/refresh")
def refresh(payload: dict, session: Session = Depends(get_db)):
    token = payload.get("refresh_token") if isinstance(payload, dict) else None
    if not isinstance(token, str) or not token:
        raise HTTPException(status_code=401, detail="Session expired. Sign in again.")
    from app.core.security import decode_jwt_token

    try:
        claims = decode_jwt_token(token, expected_type="refresh")
    except (ValueError, PermissionError):
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token.")
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    record = session.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update())
    now = _now()
    if record is None or record.revoked_at or record.consumed_at or record.expires_at <= now:
        raise HTTPException(status_code=401, detail="Refresh token is no longer valid.")
    old_session = session.scalar(select(UserSession).where(UserSession.session_id == record.session_id).with_for_update())
    user = session.get(User, int(claims["sub"]))
    if old_session is None or old_session.revoked_at or user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Session is no longer active.")
    record.consumed_at = now
    record.revoked_at = now
    old_session.revoked_at = now
    tokens = _issue_tokens(session, user, claims["role"], claims.get("portal_scope", "CUSTOMER"), claims.get("kyc_status"))
    session.commit()
    return {**tokens, "user_id": str(user.id), "role": claims["role"], "portal_scope": claims.get("portal_scope")}


@router.post("/logout", status_code=204)
def logout(payload: dict, session: Session = Depends(get_db)):
    token = payload.get("refresh_token") if isinstance(payload, dict) else None
    if not isinstance(token, str) or not token:
        return None
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    record = session.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update())
    if record is not None:
        now = _now()
        record.revoked_at = now
        current = session.scalar(select(UserSession).where(UserSession.session_id == record.session_id).with_for_update())
        if current is not None:
            current.revoked_at = now
        session.commit()
    return None
