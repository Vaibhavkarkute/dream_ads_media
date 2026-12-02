"""Process-local HTTP metrics and safe application monitoring snapshots.

These counters are intentionally kept in memory and must not be interpreted as
cluster-wide totals. Labels are limited to method and status to avoid exposing
request paths, identities, or other high-cardinality/sensitive values.
"""
from datetime import datetime, timezone
import math
import threading
import time
from collections import deque
from collections import defaultdict
from typing import Dict, Tuple

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.db import engine

BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)
_lock = threading.Lock()
_request_counts: Dict[Tuple[str, int], int] = defaultdict(int)
_histogram_counts: Dict[Tuple[str, int, float], int] = defaultdict(int)
_duration_sums: Dict[Tuple[str, int], float] = defaultdict(float)
_webhook_results = {"success": 0, "failure": 0}
_process_started_monotonic = time.monotonic()
_process_started_at = datetime.now(timezone.utc)
_request_events = deque(maxlen=1000)


def observe_request_event(event: dict) -> None:
    """Keep a bounded, secret-free request trace window for developer triage."""
    safe = {key: event.get(key) for key in ("timestamp", "request_id", "method", "path", "status", "duration_ms", "error")}
    with _lock:
        _request_events.append(safe)


def recent_request_events(limit: int = 100) -> list[dict]:
    with _lock:
        return list(_request_events)[-max(1, min(int(limit), 1000)):][::-1]


def observe_request(method: str, status: int, duration_seconds: float) -> None:
    # Normalize labels to bounded, safe values even if a caller is misconfigured.
    safe_method = method.upper() if method.upper() in {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"} else "OTHER"
    safe_status = status if isinstance(status, int) and 100 <= status <= 599 else 500
    duration = duration_seconds if math.isfinite(duration_seconds) else 0.0
    duration = max(0.0, duration)
    key = (safe_method, safe_status)
    with _lock:
        _request_counts[key] += 1
        _duration_sums[key] += duration
        for bucket in BUCKETS:
            if duration <= bucket:
                _histogram_counts[(safe_method, safe_status, bucket)] += 1


def observe_webhook_result(success: bool) -> None:
    with _lock:
        _webhook_results["success" if success else "failure"] += 1


def database_pool_snapshot() -> dict:
    pool = engine.pool
    def read(name: str):
        return getattr(pool, name, lambda: 0)()

    try:
        return {
            "checked_in": int(read("checkedin")),
            "checked_out": int(read("checkedout")),
            "size": int(read("size")),
            "overflow": int(read("overflow")),
        }
    except (TypeError, ValueError):
        return {"checked_in": 0, "checked_out": 0, "size": 0, "overflow": 0}


def probe_database() -> dict:
    """Return a bounded database probe result without leaking connection details."""
    started = time.perf_counter()
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "available", "latency_ms": round((time.perf_counter() - started) * 1000, 2)}
    except SQLAlchemyError:
        return {"status": "unavailable", "latency_ms": round((time.perf_counter() - started) * 1000, 2)}


def get_runtime_metrics_snapshot() -> dict:
    """Build a non-sensitive snapshot of counters from this process only."""
    with _lock:
        counts = dict(_request_counts)
        sums = dict(_duration_sums)
        histogram = dict(_histogram_counts)

    total = sum(counts.values())
    client_errors = sum(count for (_, status), count in counts.items() if 400 <= status < 500)
    server_errors = sum(count for (_, status), count in counts.items() if status >= 500)
    duration_sum = sum(sums.values())
    # The stored buckets are cumulative. If the percentile exceeds the largest
    # finite bucket, report null rather than suggesting a misleading 10s value.
    p95_ms = None
    if total:
        target = math.ceil(total * 0.95)
        for bucket in BUCKETS:
            bucket_count = sum(
                histogram.get((method, status, bucket), 0)
                for method, status in counts
            )
            if bucket_count >= target:
                p95_ms = round(bucket * 1000, 2)
                break

    return {
        "scope": "process_local",
        "aggregated_across_workers": False,
        "resets_on_process_restart": True,
        "requests_total": total,
        "requests_4xx": client_errors,
        "requests_5xx": server_errors,
        "average_latency_ms": round((duration_sum / total) * 1000, 2) if total else None,
        "approximate_p95_latency_ms": p95_ms,
        "requests_by_method_status": [
            {"method": method, "status": status, "count": count}
            for (method, status), count in sorted(counts.items())
        ],
        "payment_webhooks": dict(_webhook_results),
        "database_pool": database_pool_snapshot(),
    }


def get_monitoring_snapshot() -> dict:
    """Return operational state suitable for an authenticated owner dashboard."""
    database = probe_database()
    return {
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "application": {
            "name": settings.APP_NAME,
            "version": "2.1.0",
            "status": "healthy" if database["status"] == "available" else "degraded",
            "uptime_seconds": round(time.monotonic() - _process_started_monotonic, 2),
            "started_at": _process_started_at.isoformat(),
        },
        "checks": {
            "liveness": {"status": "healthy"},
            "readiness": {"status": "ready" if database["status"] == "available" else "not_ready"},
            "database": database,
        },
        "http_metrics": get_runtime_metrics_snapshot(),
    }


def render_metrics() -> str:
    lines = [
        "# HELP dreams_http_requests_total Total completed HTTP requests.",
        "# TYPE dreams_http_requests_total counter",
    ]
    with _lock:
        counts = dict(_request_counts)
        sums = dict(_duration_sums)
        histogram = dict(_histogram_counts)

    for (method, status), count in sorted(counts.items()):
        labels = f'method="{method}",status="{status}"'
        lines.append(f"dreams_http_requests_total{{{labels}}} {count}")

    with _lock:
        webhook_results = dict(_webhook_results)
    lines.extend([
        "# HELP dreams_payment_webhook_events_total Payment webhook verification outcomes.",
        "# TYPE dreams_payment_webhook_events_total counter",
        f'dreams_payment_webhook_events_total{{result="success"}} {webhook_results["success"]}',
        f'dreams_payment_webhook_events_total{{result="failure"}} {webhook_results["failure"]}',
    ])
    pool = database_pool_snapshot()
    lines.extend([
        "# HELP dreams_database_pool_connections Database pool connections by state.",
        "# TYPE dreams_database_pool_connections gauge",
        f'dreams_database_pool_connections{{state="checked_in"}} {pool["checked_in"]}',
        f'dreams_database_pool_connections{{state="checked_out"}} {pool["checked_out"]}',
        f'dreams_database_pool_connections{{state="size"}} {pool["size"]}',
        f'dreams_database_pool_connections{{state="overflow"}} {pool["overflow"]}',
    ])

    lines.extend(
        [
            "# HELP dreams_http_request_duration_seconds HTTP request latency in seconds.",
            "# TYPE dreams_http_request_duration_seconds histogram",
        ]
    )
    for (method, status), count in sorted(counts.items()):
        labels = f'method="{method}",status="{status}"'
        for bucket in BUCKETS:
            bucket_labels = f'{labels},le="{bucket:g}"'
            lines.append(
                f"dreams_http_request_duration_seconds_bucket{{{bucket_labels}}} "
                f"{histogram.get((method, status, bucket), 0)}"
            )
        lines.append(f'dreams_http_request_duration_seconds_bucket{{{labels},le="+Inf"}} {count}')
        lines.append(f"dreams_http_request_duration_seconds_sum{{{labels}}} {sums.get((method, status), 0.0):.9f}")
        lines.append(f"dreams_http_request_duration_seconds_count{{{labels}}} {count}")
    return "\n".join(lines) + "\n"
