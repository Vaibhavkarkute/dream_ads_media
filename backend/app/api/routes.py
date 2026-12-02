"""FastAPI application assembly for versioned domain routers."""
import json
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Dict

import time

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Response
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.auth import router as auth_router
from app.api.runtime import automation_worker, kernel
from app.api.v1 import banners, bookings, campaign_orders, customer, developer, enquiries, inventory, notifications, owner, payments, pricing, staff, uploads, vendor
from app.api.metrics import observe_request, observe_request_event, render_metrics
from app.core.config import settings
from app.core.dependencies import get_current_active_user
from app.db import engine, get_db
from app.workers.worker import run_durable_jobs

app = FastAPI(
    title="DreamsAdverstings OOH/DOOH Marketplace API",
    version="2.1.0",
    docs_url=None if settings.APP_ENV.lower() in {"production", "prod"} else "/api/v1/docs",
    openapi_url=None if settings.APP_ENV.lower() in {"production", "prod"} else "/api/v1/openapi.json",
)
settings.validate_production()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    max_age=600,
)
logger = logging.getLogger("dreams.api")


@app.middleware("http")
async def add_security_headers(request, call_next):
    started = time.perf_counter()
    incoming_request_id = request.headers.get("x-request-id", "")
    request_id = incoming_request_id if re.fullmatch(r"[A-Za-z0-9._-]{1,64}", incoming_request_id) else uuid.uuid4().hex
    request.state.request_id = request_id
    try:
        response = await call_next(request)
    except Exception:
        duration = time.perf_counter() - started
        if request.url.path != "/metrics":
            observe_request(request.method, 500, duration)
        event = {"event": "http_request", "timestamp": datetime.now(timezone.utc).isoformat(), "request_id": request_id, "method": request.method, "path": request.url.path, "status": 500, "duration_ms": round(duration * 1000, 2), "error": "Unhandled server exception"}
        observe_request_event(event)
        logger.exception("Unhandled API exception request_id=%s path=%s", request_id, request.url.path)
        logger.error(json.dumps(event))
        return JSONResponse({"detail": "Internal server error.", "request_id": request_id}, status_code=500, headers={
            "X-Request-ID": request_id, "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
            "Referrer-Policy": "strict-origin-when-cross-origin", "Cache-Control": "no-store",
        })
    duration = time.perf_counter() - started
    if request.url.path != "/metrics":
        observe_request(request.method, response.status_code, duration)
    response.headers["X-Request-ID"] = request_id
    event = {"event": "http_request", "timestamp": datetime.now(timezone.utc).isoformat(), "request_id": request_id, "method": request.method, "path": request.url.path, "status": response.status_code, "duration_ms": round(duration * 1000, 2), "error": "Server returned an error response" if response.status_code >= 500 else None}
    observe_request_event(event)
    logger.info(json.dumps(event))
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.get("/metrics", include_in_schema=False)
def prometheus_metrics():
    return Response(render_metrics(), media_type="text/plain; version=0.0.4; charset=utf-8")


api = APIRouter(prefix="/api/v1")


@api.get("/health")
def healthcheck():
    # Liveness only; orchestration should use /ready before sending traffic.
    return {"status": "healthy"}


@api.get("/ready")
def readiness_check():
    """Report readiness only when critical persistent storage is reachable."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail={"status": "not_ready", "checks": {"database": "unavailable"}},
        )
    return {"status": "ready", "checks": {"database": "ok"}}


@api.post("/automation/run-cycle")
def trigger_automation_cycle(user: Dict = Depends(get_current_active_user), session: Session = Depends(get_db)):
    """Owner-triggered run of the same database jobs the background worker performs every 30 seconds."""
    if user.get("role") != "owner":
        raise HTTPException(status_code=403, detail="Owner access required.")
    durable = run_durable_jobs(session=session)
    session.commit()
    return {**durable, "scope": "database", "demo_runtime": automation_worker.run_full_automation_cycle()}


@api.get("/portals/directory")
def list_interconnected_portals():
    return {"portals": kernel.portal_auth_service.PORTAL_URLS, "status": "available"}


app.include_router(api)
for domain_router in (inventory.router, banners.router, bookings.router, campaign_orders.router, customer.router, enquiries.router, notifications.router, payments.router, pricing.router, owner.router, staff.router, uploads.router, vendor.router, developer.router):
    app.include_router(domain_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")


@app.get("/")
def root_index():
    return {
        "service": "DreamsAdverstings OOH/DOOH Marketplace API",
        "status": "running",
        "docs_url": None if settings.APP_ENV.lower() in {"production", "prod"} else "/api/v1/docs",
        "health_url": "/api/v1/health",
    }
