"""FastAPI dependencies for consistent identity and least-privilege checks.

Claims are signature-verified by :func:`decode_jwt_token`. User deactivation and
refresh-token revocation require a persistent session store and are intentionally
not inferred from untrusted request headers.
"""
import datetime as dt
from typing import Callable, Dict, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import ROLE_PORTAL_SCOPE, check_permission, decode_jwt_token
from app.db import get_db
from app.models.entities import User, UserSession

_bearer = HTTPBearer(auto_error=False, scheme_name="BearerAuth")


def get_current_active_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    session: Session = Depends(get_db),
) -> Dict:
    """Return verified access-token claims or a uniform 401 response."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        claims = decode_jwt_token(credentials.credentials, expected_type="access")
    except (ValueError, PermissionError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if claims.get("is_active") is False:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is inactive.")
    # Access tokens are accepted only while their database session and account remain active.
    session_id = claims.get("jti")
    try:
        user_id = int(claims.get("sub", ""))
    except (TypeError, ValueError):
        user_id = 0
    db_session = session.scalar(select(UserSession).where(UserSession.session_id == session_id)) if session_id else None
    account = session.get(User, user_id) if user_id else None
    now = dt.datetime.utcnow()
    if (
        db_session is None or db_session.revoked_at is not None or db_session.expires_at <= now
        or account is None or not account.is_active or account.is_deleted
        or db_session.user_id != user_id or db_session.portal_scope != claims.get("portal_scope")
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session is no longer active.", headers={"WWW-Authenticate": "Bearer"})
    return claims


def require_role(*roles: str) -> Callable:
    """Build a dependency that permits only one of the listed roles."""
    allowed = frozenset(roles)
    if not allowed:
        raise ValueError("require_role needs at least one role.")

    def role_guard(user: Dict = Depends(get_current_active_user)) -> Dict:
        if user.get("role") not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role.")
        return user

    return role_guard


def require_permission(permission: str) -> Callable:
    """Build a dependency that checks the server-owned role permission matrix."""
    if not permission or ":" not in permission:
        raise ValueError("Permission must use a domain:action value.")

    def permission_guard(user: Dict = Depends(get_current_active_user)) -> Dict:
        if not check_permission(str(user.get("role", "")), permission):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied.")
        return user

    return permission_guard


def require_portal_scope(*scopes: str, require_approved_vendor: bool = True) -> Callable:
    """Restrict portal APIs by scope; vendor APIs can require approved KYC."""
    allowed = frozenset(scopes)
    if not allowed:
        raise ValueError("require_portal_scope needs at least one scope.")

    def scope_guard(user: Dict = Depends(get_current_active_user)) -> Dict:
        scope = user.get("portal_scope") or ROLE_PORTAL_SCOPE.get(str(user.get("role", "")))
        if scope not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Portal scope denied.")
        if scope == "VENDOR" and require_approved_vendor and user.get("kyc_status") != "APPROVED":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Vendor verification is pending.")
        return user

    return scope_guard
