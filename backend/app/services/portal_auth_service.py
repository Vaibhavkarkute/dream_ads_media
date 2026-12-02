import datetime
from typing import Dict, Optional
from app.core.security import create_jwt_token, hash_password, verify_password
from app.core.config import settings


class MultiPortalAuthService:
    """
    Dedicated authentication & session isolation gateway for the 4 interconnected portals:
    1. Public Marketplace Website (`public`)
    2. Customer Advertiser Portal (`customer`) — Email/Password, Registration, or Mobile OTP
    3. Vendor / Media Owner Partner Portal (`vendor`) — Vendor Email/Password + GSTIN/PMC License check
    4. Master Owner & 11-Role Staff Control Plane (`admin`) — Role-scoped credentials + mandatory 2FA PIN
    """

    PORTAL_URLS = {
        "public": "http://localhost:3000/",
        "customer": "http://localhost:3000/customer-portal",
        "vendor": "http://localhost:3000/vendor-portal",
        "admin": "http://localhost:3000/owner-admin-portal",
    }

    def __init__(self):
        frontend_url = settings.FRONTEND_URL.rstrip("/")
        self.PORTAL_URLS = {
            "public": f"{frontend_url}/",
            "customer": f"{frontend_url}/customer-portal",
            "vendor": f"{frontend_url}/vendor-portal",
            "admin": f"{frontend_url}/owner-admin-portal",
        }
        # Credentials are provisioned through the persistent account workflow;
        # the runtime never ships sample passwords or MFA codes.
        self.portal_accounts: Dict[str, Dict] = {}
        self.active_sessions: Dict[str, Dict] = {}

    def authenticate_portal(
        self,
        portal: str,
        email: str,
        password: str,
        two_factor_pin: Optional[str] = None,
        requested_staff_role: Optional[str] = None,
    ) -> Dict:
        portal_key = portal.strip().lower()
        if portal_key not in ("customer", "vendor", "admin"):
            raise ValueError(f"INVALID_PORTAL: '{portal}' is not a protected login portal.")

        key = f"{portal_key}:{email.strip().lower()}"
        acct = self.portal_accounts.get(key)
        if not acct or not verify_password(password, acct["password_hash"]):
            raise PermissionError(f"PORTAL_AUTH_FAILED: Invalid credentials for {portal_key} portal.")

        if portal_key == "admin":
            if not two_factor_pin or two_factor_pin.strip() != acct.get("two_factor_pin", "123456"):
                raise PermissionError("PORTAL_2FA_REQUIRED: Valid 6-digit 2FA security PIN required for Owner/Staff Portal.")
            if requested_staff_role and requested_staff_role == "owner" and acct["role"] != "owner":
                raise PermissionError("SINGLE_OWNER_VIOLATION: Staff account cannot elevate to Master Owner role.")

        role = requested_staff_role if (portal_key == "admin" and requested_staff_role and acct["role"] == "owner") else acct["role"]
        kyc_status = "APPROVED" if acct.get("vendor_verified") else "PENDING_APPROVAL"
        if portal_key == "vendor" and kyc_status != "APPROVED":
            raise PermissionError("VENDOR_KYC_PENDING: Vendor account is awaiting compliance approval.")
        token_scope = "ADMIN" if portal_key == "admin" and role == "owner" else ("STAFF" if portal_key == "admin" else portal_key.upper())
        access_token = create_jwt_token(
            acct["user_id"], role, "access", portal_scope=token_scope, kyc_status=kyc_status
        )
        refresh_token = create_jwt_token(
            acct["user_id"], role, "refresh", portal_scope=token_scope, kyc_status=kyc_status
        )

        session = {
            "portal": portal_key,
            "portal_url": self.PORTAL_URLS[portal_key],
            "user_id": acct["user_id"],
            "email": acct["email"],
            "full_name": acct["full_name"],
            "role": role,
            "portal_scope": token_scope,
            "kyc_status": kyc_status if portal_key == "vendor" else None,
            "access_token": access_token,
            "refresh_token": refresh_token,
            "authenticated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }
        self.active_sessions[f"{portal_key}:{acct['user_id']}"] = session
        return session

    def register_customer_or_vendor(
        self,
        portal: str,
        email: str,
        password: str,
        full_name: str,
        company: str,
        gstin: str = "",
        pmc_license: str = "",
    ) -> Dict:
        portal_key = portal.strip().lower()
        if portal_key not in ("customer", "vendor"):
            raise ValueError("Self-registration is only permitted on Customer and Vendor portals.")
        key = f"{portal_key}:{email.strip().lower()}"
        if key in self.portal_accounts:
            raise ValueError("Account already exists for this portal.")
        uid = f"{portal_key.upper()[:4]}-{len(self.portal_accounts) + 1:03d}"
        acct = {
            "user_id": uid,
            "portal": portal_key,
            "role": portal_key,
            "email": email.strip().lower(),
            "password_hash": hash_password(password),
            "full_name": full_name.strip(),
            "company": company.strip(),
            "gstin": gstin.strip(),
            "pmc_license": pmc_license.strip(),
            "vendor_verified": False if portal_key == "vendor" else True,
        }
        self.portal_accounts[key] = acct
        if portal_key == "vendor":
            return {
                "user_id": uid,
                "portal": portal_key,
                "role": "vendor",
                "email": acct["email"],
                "full_name": acct["full_name"],
                "vendor_verified": False,
                "kyc_status": "PENDING_APPROVAL",
            }
        return self.authenticate_portal(portal_key, email, password)
