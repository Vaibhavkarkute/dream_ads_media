"""Developer-only control plane for diagnostics, access control, issues and sales banners."""
from __future__ import annotations

import datetime as dt
import os
import resource
import time
import uuid
from typing import Literal, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.metrics import get_monitoring_snapshot, recent_request_events
from app.core.dependencies import get_current_active_user, require_role
from app.core.security import ROLE_PERMISSIONS, STAFF_ROLES, hash_password
from app.db import get_db
from app.models.entities import AuditLog, BackgroundTaskFailure, DeveloperIssue, Role, SalesBanner, User, UserRole, UserSession
from app.services.notifications import notify_roles

router = APIRouter(prefix="/developer", tags=["developer control plane"])
_developer = require_role("developer", "owner")
_started = time.monotonic()
_cpu_sample = (time.process_time(), time.monotonic())


class RoleChange(BaseModel):
    role: str = Field(min_length=2, max_length=64)
    action: Literal["grant", "revoke"] = "grant"


class UserCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=255)
    email: EmailStr
    phone: str = Field(min_length=9, max_length=16, pattern=r"^\+[1-9][0-9]{7,14}$")
    password: str = Field(min_length=12, max_length=256)
    role: str = Field(min_length=2, max_length=64)


class IssueCreate(BaseModel):
    title: str = Field(min_length=4, max_length=180)
    description: str = Field(min_length=10, max_length=8000)
    severity: Literal["low", "medium", "high", "critical"] = "medium"
    page_url: Optional[str] = Field(default=None, max_length=1024)
    trace_id: Optional[str] = Field(default=None, max_length=64)


class IssueUpdate(BaseModel):
    status: Literal["open", "triaged", "in_progress", "blocked", "resolved"]


class BannerInput(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    location: str = Field(min_length=2, max_length=180)
    image_url: str = Field(min_length=8, max_length=1024)
    target_url: Optional[str] = Field(default=None, max_length=1024)
    placement: str = Field(default="homepage", min_length=2, max_length=64)
    status: Literal["Draft", "Active", "Paused"] = "Draft"
    starts_at: Optional[dt.datetime] = None
    ends_at: Optional[dt.datetime] = None

    @field_validator("image_url", "target_url")
    @classmethod
    def safe_web_url(cls, value):
        if value is None:
            return value
        parsed = urlparse(value)
        if parsed.scheme not in {"https", "http"} or not parsed.netloc:
            raise ValueError("Use a valid http or https URL.")
        return value

    @field_validator("ends_at")
    @classmethod
    def chronological_window(cls, value, info):
        starts = info.data.get("starts_at")
        if value and starts and value <= starts:
            raise ValueError("ends_at must be after starts_at.")
        return value


def _banner_json(row: SalesBanner) -> dict:
    return {"id": row.id, "title": row.title, "location": row.location, "image_url": row.image_url,
            "target_url": row.target_url, "placement": row.placement, "status": row.status,
            "starts_at": row.starts_at.isoformat() if row.starts_at else None,
            "ends_at": row.ends_at.isoformat() if row.ends_at else None,
            "created_at": row.created_at.isoformat(), "updated_at": row.updated_at.isoformat()}


@router.get("/overview")
def developer_overview(user=Depends(_developer), session: Session = Depends(get_db)):
    snapshot = get_monitoring_snapshot()
    try:
        load_1, load_5, load_15 = os.getloadavg()
        load = {"one_minute": round(load_1, 2), "five_minutes": round(load_5, 2), "fifteen_minutes": round(load_15, 2)}
    except (AttributeError, OSError):
        load = {"one_minute": None, "five_minutes": None, "fifteen_minutes": None}
    usage = resource.getrusage(resource.RUSAGE_SELF)
    now_cpu, now_wall = time.process_time(), time.monotonic()
    prior_cpu, prior_wall = _cpu_sample
    cpu_percent = round(max(0.0, (now_cpu - prior_cpu) / max(now_wall - prior_wall, 0.001) * 100), 1)
    globals()["_cpu_sample"] = (now_cpu, now_wall)
    issues = session.scalars(select(DeveloperIssue).where(DeveloperIssue.is_deleted.is_(False))).all()
    banners = session.scalars(select(SalesBanner).where(SalesBanner.is_deleted.is_(False))).all()
    failures = session.scalars(select(BackgroundTaskFailure).where(BackgroundTaskFailure.resolved_at.is_(None)).limit(100)).all()
    return {
        **snapshot,
        "process": {"cpu_percent_sample": cpu_percent, "cpu_time_seconds": round(now_cpu, 2),
                    "max_rss_mb": round(usage.ru_maxrss / (1024 * 1024), 2) if os.uname().sysname == "Darwin" else round(usage.ru_maxrss / 1024, 2),
                    "load_average": load, "uptime_seconds": round(now_wall - _started, 2)},
        "queues": {"open_issues": sum(1 for issue in issues if issue.status != "resolved"),
                   "unresolved_background_failures": len(failures),
                   "active_sales_banners": sum(1 for banner in banners if banner.status == "Active")},
        "data_scope": "This API process and its configured database. CPU/load and HTTP counters are process/host local; not cluster aggregates.",
    }


@router.get("/endpoints")
def endpoint_catalog(user=Depends(_developer)):
    """Expose the registered API contract with auth and recent request observations."""
    from app.api.routes import app as api_app
    schema = api_app.openapi()
    observed = recent_request_events(1000)
    grouped: dict[tuple[str, str], dict] = {}
    for event in observed:
        key = (event["method"], event["path"])
        row = grouped.setdefault(key, {"requests_recent": 0, "errors_recent": 0, "last_status": None, "last_seen": None})
        row["requests_recent"] += 1
        row["errors_recent"] += int(event["status"] >= 500)
        if row["last_seen"] is None:
            row["last_status"] = event["status"]
            row["last_seen"] = event["timestamp"]
    operations = []
    for path, methods in schema.get("paths", {}).items():
        for method, operation in methods.items():
            if method.lower() not in {"get", "post", "put", "patch", "delete", "options", "head"}:
                continue
            security = operation.get("security", [])
            observations = grouped.get((method.upper(), path), {})
            operations.append({"method": method.upper(), "path": path, "summary": operation.get("summary", ""),
                               "tags": operation.get("tags", []), "authentication_required": bool(security),
                               "requests_recent": observations.get("requests_recent", 0),
                               "errors_recent": observations.get("errors_recent", 0),
                               "last_status": observations.get("last_status"), "last_seen": observations.get("last_seen")})
    return {"count": len(operations), "scope": "registered OpenAPI routes and last 1,000 process-local request events",
            "operations": sorted(operations, key=lambda item: (item["path"], item["method"]))}


@router.get("/users")
def list_users(user=Depends(_developer), session: Session = Depends(get_db),
              q: Optional[str] = Query(default=None, max_length=120), limit: int = Query(default=100, ge=1, le=250)):
    query = select(User).where(User.is_deleted.is_(False)).order_by(User.id.desc()).limit(limit)
    if q:
        query = query.where((User.email.ilike(f"%{q}%")) | (User.full_name.ilike(f"%{q}%")))
    rows = session.scalars(query).all()
    ids = [row.id for row in rows]
    pairs = session.execute(select(UserRole.user_id, Role.name).join(Role, Role.id == UserRole.role_id)
                            .where(UserRole.user_id.in_(ids), UserRole.is_deleted.is_(False), Role.is_deleted.is_(False))).all() if ids else []
    roles_by_id: dict[int, list[str]] = {user_id: [] for user_id in ids}
    for user_id, role in pairs:
        roles_by_id[user_id].append(role)
    return [{"id": row.id, "name": row.full_name, "email": row.email, "active": row.is_active,
             "roles": roles_by_id[row.id], "created_at": row.created_at.isoformat()} for row in rows]


@router.get("/roles")
def list_roles(user=Depends(_developer), session: Session = Depends(get_db)):
    roles = session.scalars(select(Role).where(Role.is_deleted.is_(False)).order_by(Role.name)).all()
    return [{"id": role.id, "name": role.name, "description": role.description,
             "protected": role.name in {"owner", "developer"}, "permissions": ROLE_PERMISSIONS.get(role.name, [])} for role in roles]


@router.post("/users", status_code=201)
def create_user(payload: UserCreate, user=Depends(_developer), session: Session = Depends(get_db)):
    role = session.scalar(select(Role).where(Role.name == payload.role, Role.is_deleted.is_(False)))
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found.")
    if payload.role in {"owner", "developer"}:
        raise HTTPException(status_code=403, detail="Owner and developer role grants are reserved for the owner administrator.")
    if payload.role not in STAFF_ROLES:
        raise HTTPException(status_code=422, detail="Use the customer/vendor signup workflow for marketplace accounts.")
    account = User(email=str(payload.email).lower(), password_hash=hash_password(payload.password),
                   full_name=payload.full_name.strip(), phone=payload.phone, is_active=True,
                   is_email_verified=False, is_phone_verified=False)
    session.add(account)
    try:
        session.flush()
        session.add(UserRole(user_id=account.id, role_id=role.id))
        session.add(AuditLog(actor_user_id=int(user.get("sub", "0")), actor_role="developer", action="user.create", entity_type="user", entity_id=str(account.id), metadata_json=f'{{"role":"{payload.role}"}}'))
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="An account with that email already exists.")
    return {"id": account.id, "name": account.full_name, "email": account.email, "role": payload.role,
            "active": account.is_active, "note": "Account created. Share the initial password through an approved secure channel."}


@router.put("/users/{user_id}/roles")
def change_user_role(user_id: int, payload: RoleChange, user=Depends(_developer), session: Session = Depends(get_db)):
    target = session.get(User, user_id)
    if target is None or target.is_deleted:
        raise HTTPException(status_code=404, detail="User not found.")
    actor_id = int(user.get("sub", "0"))
    if target.id == actor_id:
        raise HTTPException(status_code=409, detail="You cannot change your own role.")
    role = session.scalar(select(Role).where(Role.name == payload.role, Role.is_deleted.is_(False)))
    if role is None:
        raise HTTPException(status_code=404, detail="Role not found.")
    if payload.role in {"owner", "developer"}:
        raise HTTPException(status_code=403, detail="Owner and developer role grants are reserved for the owner administrator.")
    association = session.scalar(select(UserRole).where(UserRole.user_id == user_id, UserRole.role_id == role.id))
    if payload.action == "grant":
        if association and not association.is_deleted:
            return {"user_id": user_id, "role": payload.role, "action": "unchanged"}
        if association:
            association.is_deleted = False
        else:
            session.add(UserRole(user_id=user_id, role_id=role.id))
    elif association and not association.is_deleted:
        association.is_deleted = True
    else:
        return {"user_id": user_id, "role": payload.role, "action": "unchanged"}
    actor_role = str(user.get("role", "developer"))
    session.add(AuditLog(actor_user_id=actor_id, actor_role=actor_role, action=f"role.{payload.action}", entity_type="user", entity_id=str(user_id), metadata_json=f'{{"role":"{payload.role}"}}'))
    notify_roles(session, {"owner", "developer"}, event_type="access_governance",
                 title="Staff access changed",
                 body=f"{actor_role} changed role access ({payload.action}: {payload.role}) for {target.full_name} ({target.email}). Review the access audit trail.")
    # A role change takes effect immediately; old role claims must not survive in access tokens.
    for active_session in session.scalars(select(UserSession).where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))).all():
        active_session.revoked_at = dt.datetime.utcnow()
    session.commit()
    return {"user_id": user_id, "role": payload.role, "action": payload.action}


@router.get("/logs")
def developer_logs(user=Depends(_developer), limit: int = Query(default=100, ge=1, le=500),
                   status_min: int = Query(default=0, ge=0, le=599)):
    return {"scope": "process_memory", "events": [row for row in recent_request_events(limit) if row["status"] >= status_min],
            "note": "Recent HTTP request trace summaries only. Application secrets, request bodies, query strings, and authorization headers are excluded; the ring buffer resets on restart."}


@router.get("/failures")
def developer_failures(user=Depends(_developer), session: Session = Depends(get_db), limit: int = Query(default=100, ge=1, le=250)):
    rows = session.scalars(select(BackgroundTaskFailure).order_by(BackgroundTaskFailure.failed_at.desc()).limit(limit)).all()
    return [{"id": row.id, "task_id": row.task_id, "task_name": row.task_name, "error": row.error_message[:2000],
             "attempts": row.attempts, "failed_at": row.failed_at.isoformat(),
             "resolved_at": row.resolved_at.isoformat() if row.resolved_at else None} for row in rows]


@router.post("/issues", status_code=201)
def create_issue(payload: IssueCreate, user=Depends(get_current_active_user), session: Session = Depends(get_db)):
    actor_id = int(user.get("sub", "0"))
    code = f"DEV-{uuid.uuid4().hex[:8].upper()}"
    issue = DeveloperIssue(issue_code=code, reporter_id=actor_id, title=payload.title.strip(), description=payload.description.strip(), severity=payload.severity, page_url=payload.page_url, trace_id=payload.trace_id)
    session.add(issue)
    notify_roles(session, {"owner", "developer"}, event_type="technical_issue",
                 title=f"Application issue reported · {payload.severity}",
                 body=f"{code}: {payload.title.strip()} · {payload.page_url or 'page unavailable'} · Trace {payload.trace_id or 'not supplied'}. Open the developer issue queue to triage.")
    session.commit()
    return {"id": issue.id, "issue_code": issue.issue_code, "status": issue.status, "created_at": issue.created_at.isoformat()}


@router.get("/issues")
def list_issues(user=Depends(_developer), session: Session = Depends(get_db), status_filter: Optional[str] = Query(default=None, alias="status"), limit: int = Query(default=100, ge=1, le=250)):
    query = select(DeveloperIssue).where(DeveloperIssue.is_deleted.is_(False)).order_by(DeveloperIssue.created_at.desc()).limit(limit)
    if status_filter:
        query = query.where(DeveloperIssue.status == status_filter)
    rows = session.scalars(query).all()
    return [{"id": row.id, "issue_code": row.issue_code, "title": row.title, "description": row.description,
             "severity": row.severity, "status": row.status, "page_url": row.page_url, "trace_id": row.trace_id,
             "reporter_id": row.reporter_id, "created_at": row.created_at.isoformat()} for row in rows]


@router.patch("/issues/{issue_id}")
def update_issue(issue_id: int, payload: IssueUpdate, user=Depends(_developer), session: Session = Depends(get_db)):
    issue = session.get(DeveloperIssue, issue_id)
    if issue is None or issue.is_deleted:
        raise HTTPException(status_code=404, detail="Issue not found.")
    issue.status = payload.status
    session.commit()
    return {"id": issue.id, "issue_code": issue.issue_code, "status": issue.status}


@router.get("/banners")
def list_banners(user=Depends(_developer), session: Session = Depends(get_db)):
    rows = session.scalars(select(SalesBanner).where(SalesBanner.is_deleted.is_(False)).order_by(SalesBanner.created_at.desc())).all()
    return [_banner_json(row) for row in rows]


@router.post("/banners", status_code=201)
def create_banner(payload: BannerInput, user=Depends(_developer), session: Session = Depends(get_db)):
    banner = SalesBanner(**payload.model_dump(), created_by_id=int(user.get("sub", "0")))
    session.add(banner)
    session.flush()
    session.add(AuditLog(actor_user_id=int(user.get("sub", "0")), actor_role=str(user.get("role", "developer")), action="banner.create", entity_type="sales_banner", entity_id=str(banner.id)))
    session.commit()
    return _banner_json(banner)


@router.patch("/banners/{banner_id}")
def update_banner(banner_id: int, payload: BannerInput, user=Depends(_developer), session: Session = Depends(get_db)):
    banner = session.get(SalesBanner, banner_id)
    if banner is None or banner.is_deleted:
        raise HTTPException(status_code=404, detail="Sales banner not found.")
    for key, value in payload.model_dump().items():
        setattr(banner, key, value)
    session.add(AuditLog(actor_user_id=int(user.get("sub", "0")), actor_role=str(user.get("role", "developer")), action="banner.update", entity_type="sales_banner", entity_id=str(banner.id)))
    session.commit()
    return _banner_json(banner)


@router.delete("/banners/{banner_id}", status_code=204)
def delete_banner(banner_id: int, user=Depends(_developer), session: Session = Depends(get_db)):
    banner = session.get(SalesBanner, banner_id)
    if banner is None or banner.is_deleted:
        raise HTTPException(status_code=404, detail="Sales banner not found.")
    banner.is_deleted = True
    session.add(AuditLog(actor_user_id=int(user.get("sub", "0")), actor_role=str(user.get("role", "developer")), action="banner.archive", entity_type="sales_banner", entity_id=str(banner.id)))
    session.commit()
