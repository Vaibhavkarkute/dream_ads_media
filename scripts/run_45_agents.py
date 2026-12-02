#!/usr/bin/env python3
"""DreamsAdverstings 45-agent verification orchestrator.

Loads the agent definitions in ``.claude/agents/{developer,vendor,staff,owner}/*.md`` and
runs each agent's checks against the real codebase:

* generic checks driven by each definition's frontmatter: owned files exist and compile,
  declared FastAPI endpoints are registered, declared SQLAlchemy models exist, frontend
  API calls in owned files resolve to live routes, and declared pytest cases pass;
* agent-specific probes that execute real code: HTTP flows against the FastAPI app on an
  isolated in-memory SQLite database, service-level invariants, Alembic upgrade/compare,
  TypeScript type-check, Playwright spec listing, compose/Nginx/Terraform consistency.

Nothing here talks to a real database, payment provider or messaging provider, and the
script writes only inside this repository (``.agent-runtime/`` scratch space, the status
report, and files regenerated with ``--repair``).

Usage (from the repository root, with backend requirements installed)::

    python scripts/run_45_agents.py --all                 # all 45 agents + status report
    python scripts/run_45_agents.py --division vendor     # one division
    python scripts/run_45_agents.py --agent V01           # one agent
    python scripts/run_45_agents.py --agent D01 --repair  # regenerate docs/api/OPENAPI_REFERENCE.md
    python scripts/run_45_agents.py --list                # list agents

Exit status is 0 only when every selected agent is HEALTHY / ACTIVE.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import hmac
import io
import json
import logging
import os
import random
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import traceback
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

sys.dont_write_bytecode = True  # backend modules are imported lazily below and must never leave __pycache__ behind (D06)

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
AGENT_DIR_CANDIDATES = [ROOT / ".claude" / "agents", ROOT / "agents"]  # .claude/agents is canonical; agents/ is a legacy fallback
RUNTIME = ROOT / ".agent-runtime"
REPORT_PATH = ROOT / "docs" / "operations" / "AGENT_45_STATUS_REPORT.md"
OPENAPI_REFERENCE = ROOT / "docs" / "api" / "OPENAPI_REFERENCE.md"

DIVISION_ORDER = ["developer", "vendor", "staff", "owner"]  # dependency order
DIVISION_PREFIX = {"developer": "D", "vendor": "V", "staff": "S", "owner": "O"}
EXPECTED_COUNTS = {"vendor": 11, "staff": 11, "owner": 11, "developer": 12}
REQUIRED_KEYS = ["id", "name", "title", "description", "division", "role", "owned_files", "api_endpoints", "verification_command"]
LIST_KEYS = ["owned_files", "api_endpoints", "models", "tests", "probes", "depends_on"]
PORTAL_PREFIXES = ["/customer-portal", "/vendor-portal", "/owner-admin-portal", "/staff-portal", "/developer-portal"]

# Routes that are intentionally reachable without a session (O10 route_auth_sweep).
PUBLIC_ROUTES = {
    ("GET", "/"), ("GET", "/metrics"),
    ("GET", "/api/v1/health"), ("GET", "/api/v1/ready"), ("GET", "/api/v1/portals/directory"),
    ("GET", "/api/v1/inventory"), ("GET", "/api/v1/map/pins"), ("GET", "/api/v1/map/status"),
    ("GET", "/api/v1/inventory/forecast"), ("GET", "/api/v1/qr/{qr_token_or_asset_id}"),
    ("GET", "/api/v1/reviews"), ("GET", "/api/v1/banners/active"), ("POST", "/api/v1/enquiries"),
    ("POST", "/api/v1/auth/login"), ("POST", "/api/v1/auth/register"), ("POST", "/api/v1/auth/otp/request"),
    ("POST", "/api/v1/auth/otp/verify"), ("POST", "/api/v1/auth/refresh"), ("POST", "/api/v1/auth/logout"),
    # Razorpay calls this; authenticity comes from the HMAC over the raw body (probe razorpay_webhook_guard).
    ("POST", "/api/v1/payments/razorpay/webhook"),
}

PASS, INFO, WARN, FAIL = "PASS", "INFO", "WARN", "FAIL"
HEALTHY, DEGRADED, FAILED = "HEALTHY / ACTIVE", "DEGRADED", "FAILED"
PARAM = "{param}"
_ORIGINAL_ENV = dict(os.environ)


# ═════════════════════════════════════ result model ═════════════════════════════════════
class CheckFailed(Exception):
    """Raised by a probe when an invariant does not hold."""


class CheckWarning(Exception):
    """Raised by a probe when it could not run fully (missing toolchain, optional input)."""


def ensure(condition: Any, message: str) -> None:
    if not condition:
        raise CheckFailed(message)


@dataclass
class Check:
    name: str
    status: str
    detail: str = ""


@dataclass
class Agent:
    id: str
    name: str
    title: str
    division: str
    role: str
    owned_files: List[str]
    api_endpoints: List[str]
    models: List[str]
    tests: List[str]
    probes: List[str]
    depends_on: List[str]
    verification_command: str
    path: Path
    meta: Dict[str, Any]


@dataclass
class AgentResult:
    agent: Agent
    checks: List[Check] = field(default_factory=list)
    seconds: float = 0.0

    @property
    def status(self) -> str:
        states = {check.status for check in self.checks}
        if FAIL in states:
            return FAILED
        if WARN in states:
            return DEGRADED
        return HEALTHY


# ═════════════════════════════════════ agent definitions ═════════════════════════════════
def _scalar(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] == '"':
        return json.loads(value)
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    return value


def parse_frontmatter(text: str) -> Tuple[Dict[str, Any], str]:
    """Parse the YAML subset used by agent files (scalars, quoted strings, block/empty lists)."""
    if not text.startswith("---\n"):
        raise ValueError("missing opening '---' frontmatter fence")
    end = text.find("\n---\n", 4)
    if end < 0:
        raise ValueError("missing closing '---' frontmatter fence")
    data: Dict[str, Any] = {}
    key: Optional[str] = None
    for raw in text[4:end].splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        item = re.match(r"^\s*-\s+(.*)$", raw)
        if item:
            if key is None or not isinstance(data.get(key), list):
                raise ValueError(f"list item outside a list: {raw!r}")
            data[key].append(_scalar(item.group(1)))
            continue
        pair = re.match(r"^([A-Za-z_]\w*):\s*(.*)$", raw)
        if not pair:
            raise ValueError(f"unparseable frontmatter line: {raw!r}")
        key, value = pair.group(1), pair.group(2).strip()
        if value in ("", "[]"):
            data[key] = []
        elif value.startswith("[") and value.endswith("]"):
            data[key] = [_scalar(part) for part in value[1:-1].split(",") if part.strip()]
        else:
            data[key] = _scalar(value)
    return data, text[end + 5:]


def agents_dir() -> Path:
    for candidate in AGENT_DIR_CANDIDATES:
        if any((candidate / division).is_dir() for division in DIVISION_ORDER):
            return candidate
    return AGENT_DIR_CANDIDATES[0]


def load_agents() -> Tuple[List[Agent], List[str]]:
    agents: List[Agent] = []
    errors: List[str] = []
    for division in DIVISION_ORDER:
        folder = agents_dir() / division
        for path in sorted(folder.glob("*.md")) if folder.is_dir() else []:
            if not re.match(r"^[vsod]\d\d-[a-z0-9-]+\.md$", path.name):
                continue
            try:
                meta, _body = parse_frontmatter(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                errors.append(f"{path.relative_to(ROOT)}: {exc}")
                continue
            for list_key in LIST_KEYS:
                meta.setdefault(list_key, [])
            agents.append(Agent(
                id=str(meta.get("id", "")), name=str(meta.get("name", "")), title=str(meta.get("title") or meta.get("name", "")),
                division=str(meta.get("division", "")),
                role=str(meta.get("role", "")), owned_files=list(meta["owned_files"]), api_endpoints=list(meta["api_endpoints"]),
                models=list(meta["models"]), tests=list(meta["tests"]), probes=list(meta["probes"]),
                depends_on=list(meta["depends_on"]), verification_command=str(meta.get("verification_command", "")),
                path=path, meta=meta,
            ))
    return agents, errors


def dependency_order(agents: List[Agent]) -> Tuple[List[Agent], List[str]]:
    """Order agents so every agent runs after its ``depends_on`` agents.

    Ties break by division (Developer → Vendor → Staff → Owner) and then by ID, so the run order only deviates from
    the plain roster where a declared dependency requires it. A dependency on a later division or a cycle is a roster
    error; the agents involved keep their roster position so the run still completes.
    """
    import heapq

    rank = {division: index for index, division in enumerate(DIVISION_ORDER)}
    by_id = {agent.id: agent for agent in agents}
    errors: List[str] = []
    for agent in agents:
        for dep in agent.depends_on:
            if dep in by_id and rank.get(by_id[dep].division, 99) > rank.get(agent.division, 99):
                errors.append(f"{agent.id} depends on {dep}, which belongs to a later division ({by_id[dep].division})")
    pending = {agent.id: {d for d in agent.depends_on if d in by_id and d != agent.id} for agent in agents}
    dependants: Dict[str, List[str]] = {agent.id: [] for agent in agents}
    for agent_id, deps in pending.items():
        for dep in deps:
            dependants[dep].append(agent_id)
    key = lambda agent_id: (rank.get(by_id[agent_id].division, 99), agent_id)  # noqa: E731
    ready = [key(agent_id) for agent_id, deps in pending.items() if not deps]
    heapq.heapify(ready)
    ordered: List[Agent] = []
    while ready:
        _, agent_id = heapq.heappop(ready)
        ordered.append(by_id[agent_id])
        for child in dependants[agent_id]:
            pending[child].discard(agent_id)
            if not pending[child]:
                heapq.heappush(ready, key(child))
    if len(ordered) < len(agents):
        stuck = sorted((agent_id for agent_id, deps in pending.items() if deps), key=key)
        errors.append(f"dependency cycle among {stuck}")
        ordered.extend(by_id[agent_id] for agent_id in stuck)
    return ordered, errors


# ═════════════════════════════════════ shared helpers ════════════════════════════════════
def rel(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def discard(path: Path) -> None:
    """Remove a scratch file; tolerate filesystems that forbid deletes (sync mounts, read-only caches)."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def expand_owned(pattern: str) -> List[Path]:
    """Literal path first (Next.js folders contain [brackets]); glob only when the literal is absent."""
    literal = ROOT / pattern
    if literal.exists():
        return [literal]
    if any(char in pattern for char in "*?"):
        return sorted(path for path in ROOT.glob(pattern) if path.is_file())
    return []


def run_command(command: Sequence[str], cwd: Path, timeout: int = 600, env: Optional[Dict[str, str]] = None) -> subprocess.CompletedProcess:
    merged = dict(_ORIGINAL_ENV)
    merged["PYTHONDONTWRITEBYTECODE"] = "1"
    merged.update(env or {})
    return subprocess.run(list(command), cwd=str(cwd), capture_output=True, text=True, timeout=timeout, env=merged)


def tail(text: str, lines: int = 12) -> str:
    return "\n".join(text.strip().splitlines()[-lines:])


def ts_interface_keys(source: str, name: str) -> Tuple[set, set]:
    """Return (required, optional) top-level member names of a TS interface or object type alias."""
    match = re.search(rf"(?:export\s+)?(?:interface\s+{name}\b[^{{]*|type\s+{name}\s*=\s*)\{{", source)
    if not match:
        raise CheckFailed(f"TypeScript type {name} not found")
    index, depth, start = match.end() - 1, 0, match.end()
    for cursor in range(index, len(source)):
        char = source[cursor]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                body = source[start:cursor]
                break
    else:
        raise CheckFailed(f"TypeScript type {name} is not closed")
    required, optional, depth, member = set(), set(), 0, ""
    for char in body + ";":
        if char in "{[(<":
            depth += 1
        elif char in "}])>":
            depth -= 1
        if depth == 0 and char in ";\n,":
            hit = re.match(r"^\s*(?:readonly\s+)?([A-Za-z_]\w*)(\?)?\s*:", member)
            if hit:
                (optional if hit.group(2) else required).add(hit.group(1))
            member = ""
        else:
            member += char
    return required, optional


# ── TypeScript call-site scanning ──────────────────────────────────────────────────────────
def _skip_string(src: str, j: int, quote: str) -> int:
    j += 1
    while j < len(src):
        if src[j] == "\\":
            j += 2
            continue
        if src[j] == quote or src[j] == "\n":
            return j + 1
        j += 1
    return j


def _skip_template(src: str, j: int) -> int:
    j += 1
    while j < len(src):
        char = src[j]
        if char == "\\":
            j += 2
            continue
        if char == "`":
            return j + 1
        if char == "$" and src[j + 1:j + 2] == "{":
            depth, j = 1, j + 2
            while j < len(src) and depth:
                inner = src[j]
                if inner in "'\"":
                    j = _skip_string(src, j, inner)
                    continue
                if inner == "`":
                    j = _skip_template(src, j)
                    continue
                depth += inner == "{"
                depth -= inner == "}"
                j += 1
            continue
        j += 1
    return j


def _balanced(src: str, open_index: int) -> Tuple[str, int]:
    pairs = {"(": ")", "<": ">", "{": "}", "[": "]"}
    opener = src[open_index]
    depth, j = 0, open_index
    while j < len(src):
        char = src[j]
        if char in "'\"":
            j = _skip_string(src, j, char)
            continue
        if char == "`":
            j = _skip_template(src, j)
            continue
        if opener == "<" and src[j:j + 2] == "=>":
            j += 2
            continue
        if char == opener:
            depth += 1
        elif char == pairs[opener]:
            depth -= 1
            if depth == 0:
                return src[open_index + 1:j], j
        j += 1
    raise ValueError("unbalanced expression")


def _split_top(text: str, separator: str) -> List[str]:
    parts, depth, current, j = [], 0, "", 0
    while j < len(text):
        char = text[j]
        if char in "'\"":
            end = _skip_string(text, j, char)
            current += text[j:end]
            j = end
            continue
        if char == "`":
            end = _skip_template(text, j)
            current += text[j:end]
            j = end
            continue
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        if depth == 0 and char == separator:
            parts.append(current)
            current = ""
        else:
            current += char
        j += 1
    parts.append(current)
    return parts


def _template_to_path(literal: str) -> str:
    """Turn a JS string/template/concatenation into a path with {param} placeholders."""
    pieces = []
    for part in _split_top(literal.strip(), "+"):
        part = part.strip()
        if len(part) >= 2 and part[0] == part[-1] and part[0] in "'\"":
            pieces.append(part[1:-1])
        elif len(part) >= 2 and part[0] == part[-1] == "`":
            body, out, j = part[1:-1], "", 0
            while j < len(body):
                if body[j] == "$" and body[j + 1:j + 2] == "{":
                    _, end = _balanced(body, j + 1)
                    out += PARAM
                    j = end + 1
                else:
                    out += body[j]
                    j += 1
            pieces.append(out)
        else:
            pieces.append(PARAM)
    return "".join(pieces)


@dataclass
class CallSite:
    file: Path
    line: int
    method: str
    path: str  # relative backend path ("vendor/assets/{param}") or "/api/auth/<action>"
    kind: str  # backend | auth
    raw: str


HELPER_METHODS = {"getDashboardData": "GET", "postDashboardData": "POST", "patchDashboardData": "PATCH"}


def _method_from_options(args: List[str], default: str = "GET") -> str:
    options = ",".join(args[1:])
    hit = re.search(r"method\s*:\s*['\"`](\w+)['\"`]", options)
    return hit.group(1).upper() if hit else default


def scan_call_sites(path: Path) -> List[CallSite]:
    src = read(path)
    sites: List[CallSite] = []
    names = ["fetch", *HELPER_METHODS]
    if path.name == "developer-dashboard.tsx":
        names.append("request")
    for match in re.finditer(r"\b(" + "|".join(names) + r")\b\s*", src):
        name, cursor = match.group(1), match.end()
        if cursor < len(src) and src[cursor] == "<":
            try:
                _, cursor = _balanced(src, cursor)
                cursor += 1
            except ValueError:
                continue
            while cursor < len(src) and src[cursor].isspace():
                cursor += 1
        if cursor >= len(src) or src[cursor] != "(":
            continue
        try:
            inner, _ = _balanced(src, cursor)
        except ValueError:
            continue
        args = _split_top(inner, ",")
        first = args[0].strip() if args else ""
        if not first or first[0] not in "'\"`":
            continue  # definitions and dynamic helpers are resolved through their literal call sites
        target = _template_to_path(first)
        line = src.count("\n", 0, match.start()) + 1
        if name in HELPER_METHODS:
            method, backend_path = HELPER_METHODS[name], target
        elif name == "request":
            method, backend_path = _method_from_options(args), "developer/" + target
        else:
            method = _method_from_options(args)
            if target.startswith("/api/auth/"):
                sites.append(CallSite(path, line, method, target, "auth", first))
                continue
            if target.startswith("/api/backend/"):
                backend_path = target[len("/api/backend/"):]
            elif target.startswith(PARAM + "/") and "API_BASE" in first:
                backend_path = target[len(PARAM) + 1:]
            else:
                continue
            if backend_path.startswith("developer/" + PARAM) or backend_path == PARAM + PARAM:
                continue  # generic helpers; their literal call sites are scanned instead
            if backend_path.strip("/") == PARAM:
                continue
        sites.append(CallSite(path, line, method, backend_path, "backend", first))
    return sites


def frontend_source_files() -> List[Path]:
    files: List[Path] = []
    for folder in ("app", "components", "lib", "data", "types"):
        base = FRONTEND / folder
        if base.is_dir():
            files.extend(p for p in base.rglob("*") if p.suffix in {".ts", ".tsx"} and "node_modules" not in p.parts)
    middleware = FRONTEND / "middleware.ts"
    if middleware.exists():
        files.append(middleware)
    return sorted(files)


def normalize_call_path(path: str) -> str:
    path = path.split("?", 1)[0].strip("/")
    segments = path.split("/") if path else []
    if segments and segments[-1] != PARAM and PARAM in segments[-1]:
        prefix = segments[-1].split(PARAM, 1)[0]
        if prefix:
            segments[-1] = prefix  # trailing ${query} interpolation
    return "/".join(segments)


def path_matches(template: str, concrete: str) -> bool:
    t_parts = template.strip("/").split("/")
    c_parts = concrete.strip("/").split("/")
    if len(t_parts) != len(c_parts):
        return False
    for t_seg, c_seg in zip(t_parts, c_parts):
        if t_seg.startswith("{") and t_seg.endswith("}"):
            if not c_seg:
                return False
            continue
        if PARAM in c_seg or t_seg != c_seg:
            return False
    return True


# ═════════════════════════════════════ backend runtime ═══════════════════════════════════
_BACKEND_ENV_READY = False


def prepare_backend_env() -> None:
    """Point the backend at an in-memory database and throwaway secrets before any import."""
    global _BACKEND_ENV_READY
    if _BACKEND_ENV_READY:
        return
    os.environ.update({
        "APP_ENV": "test",
        "DATABASE_URL": "sqlite://",
        "DEV_OTP_ECHO": "true",
        "DEV_OTP_BYPASS_CODE": "",
        "AWS_S3_BUCKET_NAME": "",
        "JWT_SECRET_KEY": secrets.token_urlsafe(48),
        "JWT_REFRESH_SECRET_KEY": secrets.token_urlsafe(48),
        "QR_SIGNING_SECRET_KEY": secrets.token_urlsafe(48),
        "OTP_SIGNING_SECRET": secrets.token_urlsafe(48),
        "RAZORPAY_KEY_SECRET": secrets.token_urlsafe(24),
        "RAZORPAY_WEBHOOK_SECRET": secrets.token_urlsafe(24),
        "WHATSAPP_APP_SECRET": secrets.token_urlsafe(24),
    })
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))
    logging.getLogger("dreams.api").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)  # TestClient request lines are noise in the report
    _BACKEND_ENV_READY = True


class Backend:
    """Live FastAPI application and its route table."""

    def __init__(self) -> None:
        prepare_backend_env()
        from fastapi.routing import APIRoute

        from app.api.routes import app

        self.app = app
        self.routes = [route for route in app.routes if isinstance(route, APIRoute)]
        self.operations = sorted({(method, route.path) for route in self.routes for method in route.methods - {"HEAD", "OPTIONS"}},
                                 key=lambda item: (item[1], item[0]))

    def has(self, method: str, path: str) -> bool:
        return (method.upper(), path) in self.operations

    def resolve(self, method: str, relative: str) -> Optional[str]:
        concrete = "/api/v1/" + normalize_call_path(relative)
        for op_method, template in self.operations:
            if op_method == method.upper() and path_matches(template, concrete):
                return template
        return None

    def resolve_any_method(self, relative: str) -> List[Tuple[str, str]]:
        concrete = "/api/v1/" + normalize_call_path(relative)
        return [(m, t) for m, t in self.operations if path_matches(t, concrete)]


class Sandbox:
    """FastAPI TestClient bound to a fresh in-memory SQLite schema."""

    def __init__(self, backend: Backend) -> None:
        from fastapi.testclient import TestClient
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from sqlalchemy.pool import StaticPool

        from app.db import get_db
        from app.models.entities import Base

        self.backend = backend
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False, expire_on_commit=False)
        self._get_db = get_db

        def override_get_db():
            session = self.Session()
            try:
                yield session
            finally:
                session.close()

        backend.app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(backend.app, raise_server_exceptions=False)
        self._counter = 0

    def close(self) -> None:
        self.backend.app.dependency_overrides.pop(self._get_db, None)
        self.engine.dispose()

    def _role(self, session, name: str):
        from sqlalchemy import select

        from app.models.entities import Role

        role = session.scalar(select(Role).where(Role.name == name))
        if role is None:
            role = Role(name=name, description=f"{name} (sandbox)")
            session.add(role)
            session.flush()
        return role

    def user(self, email: str, roles: Iterable[str] = (), *, password: str = "SandboxPassw0rd!2026",
             vendor_status: Optional[str] = None, phone_verified: bool = True) -> int:
        from app.core.security import hash_password
        from app.models.entities import CustomerProfile, User, UserRole, VendorProfile

        self._counter += 1
        with self.Session() as session:
            account = User(email=email, password_hash=hash_password(password), full_name=email.split("@")[0].replace("-", " ").title(),
                           phone=f"+9198{self._counter:08d}", is_active=True, is_phone_verified=phone_verified)
            session.add(account)
            session.flush()
            for name in roles:
                session.add(UserRole(user_id=account.id, role_id=self._role(session, name).id))
            if "customer" in roles:
                session.add(CustomerProfile(user_id=account.id, company_name=f"Sandbox Customer {self._counter}"))
            if vendor_status:
                session.add(VendorProfile(user_id=account.id, business_name=f"Sandbox Media {self._counter}",
                                          verification_status=vendor_status, pmc_license_no="PMC/SANDBOX/001"))
            session.commit()
            return account.id

    def headers(self, user_id: int, role: str, kyc_status: Optional[str] = None) -> Dict[str, str]:
        from app.api.auth import _issue_tokens
        from app.core.security import ROLE_PORTAL_SCOPE
        from app.models.entities import User

        with self.Session() as session:
            account = session.get(User, user_id)
            tokens = _issue_tokens(session, account, role, ROLE_PORTAL_SCOPE[role], kyc_status)
            session.commit()
        return {"Authorization": f"Bearer {tokens['access_token']}"}

    def live_asset(self, vendor_user_id: int, code: str = "DA-PUN-SBX1", format_type: str = "FL") -> int:
        from sqlalchemy import select

        from app.models.entities import Area, City, MediaAsset, MediaAvailability, MediaCategory, MediaPricing, VendorProfile

        with self.Session() as session:
            vendor = session.scalar(select(VendorProfile).where(VendorProfile.user_id == vendor_user_id))
            city = session.scalar(select(City).where(City.name == "Pune")) or City(name="Pune", state="Maharashtra", is_active=True)
            category = session.scalar(select(MediaCategory).where(MediaCategory.slug == "sandbox")) or MediaCategory(slug="sandbox", name="Sandbox", is_digital=False)
            session.add_all([city, category])
            session.flush()
            area = session.scalar(select(Area).where(Area.name == "FC Road")) or Area(city_id=city.id, name="FC Road", center_lat=18.526, center_lng=73.842)
            session.add(area)
            session.flush()
            asset = MediaAsset(asset_code=code, vendor_id=vendor.id, city_id=city.id, area_id=area.id, category_id=category.id,
                               title=f"Sandbox {code}", format_type=format_type, is_digital=format_type == "LED", width_ft=20, height_ft=20,
                               quantity=1, area_sqft=400, latitude=18.526, longitude=73.842, verification_status="Approved", is_demo_data=False)
            session.add(asset)
            session.flush()
            session.add_all([
                MediaPricing(asset_id=asset.id, display_cost_monthly=140000, installation_charge=1600, printing_charge=4800,
                             production_charge=0, min_booking_days=30, currency="INR"),
                MediaAvailability(asset_id=asset.id, available_from=dt.date.today(), available_to=None, is_immediate=True, status="Available"),
            ])
            session.commit()
            return asset.id


# ═════════════════════════════════════ shared context ════════════════════════════════════
class Context:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self._backend: Optional[Backend] = None
        self._backend_error: Optional[str] = None
        self._pytest: Optional[Dict[str, Any]] = None
        self._tsc: Optional[Check] = None
        self._call_sites: Optional[List[CallSite]] = None
        self.repairs: List[str] = []

    # backend ------------------------------------------------------------------------------
    def backend(self) -> Backend:
        if self._backend is None and self._backend_error is None:
            try:
                self._backend = Backend()
            except Exception as exc:  # noqa: BLE001 - reported as a failed check
                self._backend_error = (f"backend import failed: {exc.__class__.__name__}: {exc}. "
                                       "Install backend requirements (pip install -r backend/requirements.txt) "
                                       "and run this script with that interpreter.")
        if self._backend is None:
            raise CheckFailed(self._backend_error or "backend unavailable")
        return self._backend

    @contextlib.contextmanager
    def sandbox(self):
        box = Sandbox(self.backend())
        try:
            yield box
        finally:
            box.close()

    def kernel(self):
        self.backend()
        from app.main import MarketplacePlatformKernel

        return MarketplacePlatformKernel()

    # pytest -------------------------------------------------------------------------------
    def pytest_results(self, node_ids: Optional[List[str]] = None) -> Dict[str, Any]:
        if self._pytest is not None and (self._pytest["full"] or (node_ids and all(case_state(self._pytest["cases"], n) for n in node_ids))):
            return self._pytest
        RUNTIME.mkdir(exist_ok=True)
        junit = RUNTIME / "pytest-junit.xml"
        command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={junit}"]
        if node_ids:
            command.extend(node_ids)
        try:
            proc = run_command(command, BACKEND, timeout=900, env={"APP_ENV": "test", "DATABASE_URL": "sqlite://"})
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise CheckFailed(f"pytest could not run: {exc}")
        summary = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else proc.stderr.strip()[-300:]
        counts = {key: int(num) for num, key in re.findall(r"(\d+) (passed|failed|errors?|warnings?|skipped)", summary)}
        cases: Dict[str, str] = {}
        if junit.exists():
            for case in ET.parse(junit).getroot().iter("testcase"):
                module = case.get("classname", "").replace(".", "/")
                key = f"{module}.py::{case.get('name')}"
                state = "passed"
                for child in case:
                    if child.tag in ("failure", "error"):
                        state = "failed"
                    elif child.tag == "skipped":
                        state = "skipped"
                cases[key] = state
            discard(junit)
        result = {"full": node_ids is None, "returncode": proc.returncode, "summary": summary, "counts": counts,
                  "cases": cases, "output": proc.stdout[-4000:] + proc.stderr[-2000:]}
        if node_ids is not None and self._pytest is not None:
            merged = dict(self._pytest["cases"])
            merged.update(cases)
            result = {**result, "cases": merged, "summary": f"{len(merged)} selected cases, latest run: {summary}"}
        self._pytest = result
        return result

    # typescript ---------------------------------------------------------------------------
    def tsc(self) -> Check:
        if self._tsc is None:
            node = shutil.which("node")
            compiler = FRONTEND / "node_modules" / "typescript" / "bin" / "tsc"
            if not node or not compiler.exists():
                self._tsc = Check("typescript_typecheck", WARN, "node or frontend/node_modules missing; run `cd frontend && npm ci` to enable tsc --noEmit")
            else:
                proc = run_command([node, str(compiler), "--noEmit", "-p", "tsconfig.json"], FRONTEND, timeout=600)
                if proc.returncode == 0:
                    self._tsc = Check("typescript_typecheck", PASS, "tsc --noEmit: 0 errors")
                else:
                    self._tsc = Check("typescript_typecheck", FAIL, tail(proc.stdout + proc.stderr, 20))
        return self._tsc

    # frontend ------------------------------------------------------------------------------
    def call_sites(self) -> List[CallSite]:
        if self._call_sites is None:
            self._call_sites = [site for path in frontend_source_files() for site in scan_call_sites(path)]
        return self._call_sites

    def auth_actions(self) -> Dict[str, str]:
        source = read(FRONTEND / "app" / "api" / "auth" / "[action]" / "route.ts")
        block = re.search(r"AUTH_ENDPOINTS[^=]*=\s*\{(.*?)\};", source, re.S)
        ensure(block, "AUTH_ENDPOINTS map not found in app/api/auth/[action]/route.ts")
        return {k.strip('"\''): v for k, v in re.findall(r"([\w\"'-]+)\s*:\s*\"(/auth/[^\"]+)\"", block.group(1))}

    def resolve_site(self, site: CallSite) -> Optional[str]:
        if site.kind == "auth":
            action = site.path[len("/api/auth/"):].split("?")[0]
            actions = self.auth_actions()
            if action == "logout" or action == PARAM:
                return "/api/auth/logout" if action == "logout" else "/api/auth/{action}"
            return f"/api/auth/{action}" if action in actions else None
        return self.backend().resolve(site.method, site.path)


# ═════════════════════════════════════ probe registry ═══════════════════════════════════
PROBES: Dict[str, Callable[[Context], Any]] = {}


def probe(name: str):
    def register(func):
        PROBES[name] = func
        return func
    return register


def _json(response) -> Any:
    try:
        return response.json()
    except ValueError:
        return response.text


def _status(response, expected: int, label: str) -> Any:
    ensure(response.status_code == expected, f"{label}: expected HTTP {expected}, got {response.status_code} {str(_json(response))[:300]}")
    return _json(response)


def _contract(payload: Dict[str, Any], source_file: Path, type_name: str, label: str) -> str:
    required, optional = ts_interface_keys(read(source_file), type_name)
    ensure(isinstance(payload, dict), f"{label}: response is not an object")
    missing = sorted(required - set(payload))
    ensure(not missing, f"{label}: response lacks keys required by {type_name} ({rel(source_file)}): {', '.join(missing)}")
    extra = sorted(set(payload) - required - optional)
    return f"{label} satisfies {type_name} ({len(required)} required keys)" + (f"; extra keys not typed: {', '.join(extra)}" if extra else "")


# ── vendor division ───────────────────────────────────────────────────────────────────────
@probe("vendor_registration_gate")
def p_vendor_registration_gate(ctx: Context) -> str:
    from sqlalchemy import select

    from app.models.entities import User, VendorProfile

    with ctx.sandbox() as box:
        client = box.client
        base = {"portal": "vendor", "email": "probe-vendor@example.com", "password": "VendorProbe#2026x",
                "full_name": "Probe Vendor", "company": "Probe Media LLP", "phone": "+919812345670"}
        _status(client.post("/api/v1/auth/register", json=base), 422, "vendor without permit")
        created = _status(client.post("/api/v1/auth/register", json={**base, "pmc_license": "PMC/2026/001", "gstin": "27AAPFU0939F1ZV"}), 202, "vendor registration")
        ensure(created.get("kyc_status") == "PENDING_APPROVAL", f"new vendor kyc_status is {created.get('kyc_status')}")
        code = created.get("debug_code")
        ensure(code, "local OTP echo did not return a code (DEV_OTP_ECHO)")
        _status(client.post("/api/v1/auth/otp/verify", json={"email": base["email"], "code": code, "purpose": "registration"}), 200, "OTP verification")
        login = {"portal": "vendor", "email": base["email"], "password": base["password"]}
        blocked = _status(client.post("/api/v1/auth/login", json=login), 403, "login before approval")
        ensure("pending" in str(blocked).lower(), f"unexpected pre-approval message: {blocked}")
        with box.Session() as session:
            user = session.scalar(select(User).where(User.email == base["email"]))
            profile = session.scalar(select(VendorProfile).where(VendorProfile.user_id == user.id))
            ensure(profile.gst_number == "27AAPFU0939F1ZV", "GSTIN was not normalised and stored")
            profile.verification_status = "Approved"
            session.commit()
        granted = _status(client.post("/api/v1/auth/login", json=login), 200, "login after approval")
        ensure(granted.get("kyc_status") == "APPROVED" and granted.get("portal_scope") == "VENDOR",
               f"approved vendor got kyc_status={granted.get('kyc_status')} scope={granted.get('portal_scope')}")
    return "permit required → OTP verified → login refused while pending → approved login carries VENDOR/APPROVED"


@probe("seed_inventory_contract")
def p_seed_inventory_contract(ctx: Context) -> str:
    ctx.backend()
    from app.services.inventory_validation import validate_inventory

    records = json.loads(read(BACKEND / "app" / "seed_data.json"))
    validate_inventory(records)
    ids = [row["id"] for row in records]
    ensure(len(records) == 156, f"seed has {len(records)} records, expected the documented 156")
    ensure(len(set(ids)) == len(ids), "duplicate asset IDs in seed_data.json")
    formats: Dict[str, int] = {}
    for row in records:
        formats[row["format_code"]] = formats.get(row["format_code"], 0) + 1
    ensure(formats.get("LED", 0) > 0, "seed contains no LED inventory")
    return f"156 valid records, unique IDs; formats {dict(sorted(formats.items()))}"


@probe("public_inventory_endpoint")
def p_public_inventory_endpoint(ctx: Context) -> str:
    with ctx.sandbox() as box:
        client = box.client
        everything = _status(client.get("/api/v1/inventory"), 200, "GET /inventory")
        ensure(isinstance(everything.get("items"), list) and everything.get("total", 0) >= 1, "inventory response has no items/total")
        page = _status(client.get("/api/v1/inventory", params={"limit": 5, "offset": 0}), 200, "paginated inventory")
        ensure(len(page["items"]) <= 5, "limit=5 returned more than 5 items")
        led = _status(client.get("/api/v1/inventory", params={"format_code": "LED"}), 200, "LED filter")
        ensure(all(item["format_code"] == "LED" for item in led["items"]), "format filter leaked non-LED items")
        bad_range = client.get("/api/v1/inventory", params={"min_price": 900000, "max_price": 1000})
        ensure(bad_range.status_code == 422, f"inverted price range returned {bad_range.status_code}, expected 422")
        half_dates = client.get("/api/v1/inventory", params={"start_date": dt.date.today().isoformat()})
        ensure(half_dates.status_code == 422, f"start_date without end_date returned {half_dates.status_code}, expected 422")
    return f"{everything['total']} public items; pagination, LED filter and 422 validation verified"


def _vendor_estimate_paise(lines: List[Dict[str, Any]], months: int, extra: float, intra: bool, commission_pct: int, gst_pct: int) -> Dict[str, int]:
    """Python replay of the integer-paise algorithm in vendor-billing-estimate.tsx."""
    def to_paise(value: float) -> int:
        return int(max(0.0, value) * 100 + 0.5)

    def percent_of(paise: int, percent: int) -> int:
        return (paise * percent + 50) // 100

    media = sum(to_paise(line["rate"]) * months for line in lines)
    installation = sum(0 if line["led"] else to_paise(line["install"]) for line in lines)
    printing = sum(0 if line["led"] else to_paise(line["print"]) for line in lines)
    services = to_paise(extra)
    commission = percent_of(media, commission_pct)
    taxable = media + installation + printing + services + commission
    gst = percent_of(taxable, gst_pct)
    cgst = (gst + 1) // 2 if intra else 0
    sgst = gst - cgst if intra else 0
    igst = 0 if intra else gst
    return {"commission": commission, "taxable": taxable, "cgst": cgst, "sgst": sgst, "igst": igst, "total": taxable + cgst + sgst + igst}


@probe("vendor_estimate_parity")
def p_vendor_estimate_parity(ctx: Context) -> str:
    ctx.backend()
    from app.core.config import settings
    from app.services.gst_billing_service import IndianGSTBillingService
    from app.services.pricing_engine import calculate_quotation_pricing

    source = read(FRONTEND / "components" / "portal" / "vendor-billing-estimate.tsx")

    def constant(name: str) -> str:
        hit = re.search(rf"const {name}\s*=\s*['\"]?([\w.]+)['\"]?", source)
        ensure(hit, f"{name} not found in vendor-billing-estimate.tsx")
        return hit.group(1)

    commission_pct, gst_pct, state = int(constant("COMMISSION_RATE_PERCENT")), int(constant("GST_RATE_PERCENT")), constant("COMPANY_STATE_CODE")
    ensure(commission_pct == round(settings.PLATFORM_COMMISSION_RATE * 100), f"UI commission {commission_pct}% ≠ server {settings.PLATFORM_COMMISSION_RATE:.2%}")
    ensure(gst_pct == round(settings.GST_TAX_RATE * 100), f"UI GST {gst_pct}% ≠ server {settings.GST_TAX_RATE:.2%}")
    ensure(state == IndianGSTBillingService().company_config["state_code"], f"UI company state {state} ≠ GST service state code")
    ensure("percentOf(media, COMMISSION_RATE_PERCENT)" in source, "vendor estimate no longer applies commission to media value only")
    ensure(re.search(r"isLed \? 0", source), "vendor estimate no longer zeroes install/print for LED")
    rng = random.Random(4517)
    for sample in range(200):
        lines = []
        for index in range(rng.randint(1, 4)):
            led = rng.random() < 0.3
            lines.append({"id": f"P{sample}-{index}", "led": led, "rate": rng.choice([45000, 120000, 87500.5, 199999.99, rng.randint(5000, 400000)]),
                          "install": rng.choice([0, 1600, 2400.75, rng.randint(0, 9000)]), "print": rng.choice([0, 4800, 3600.25, rng.randint(0, 15000)])})
        months, extra, intra = rng.randint(1, 12), rng.choice([0, 500, 2499.5, rng.randint(0, 20000)]), rng.random() < 0.5
        ui = _vendor_estimate_paise(lines, months, extra, intra, commission_pct, gst_pct)
        server = calculate_quotation_pricing(
            [{"id": line["id"], "title": line["id"], "display_cost_pm": str(line["rate"]), "duration_months": months,
              "installation_cost": str(line["install"]), "printing_cost": str(line["print"]), "format_code": "LED" if line["led"] else "FL",
              "is_digital": line["led"], "area_sqft": 400} for line in lines],
            additional_services_inr=str(extra), place_of_supply_state_code="27" if intra else "29")
        for key, server_key in (("commission", "platform_commission"), ("taxable", "taxable_amount"), ("cgst", "cgst_amount"),
                                ("sgst", "sgst_amount"), ("igst", "igst_amount"), ("total", "grand_total")):
            ensure(ui[key] == round(server[server_key] * 100),
                   f"basket {sample}: vendor estimate {key}={ui[key] / 100:.2f} but server {server_key}={server[server_key]:.2f}")
    return f"constants match settings ({commission_pct}% commission, {gst_pct}% GST, state {state}); 200 random baskets reconcile to the paisa"


@probe("booking_engine_overlap")
def p_booking_engine_overlap(ctx: Context) -> str:
    kernel = ctx.kernel()
    engine = kernel.booking_engine
    static = next(item for item in kernel.inventory if not item.get("is_digital") and item.get("status") == "Approved")
    other = next(item for item in kernel.inventory if not item.get("is_digital") and item["id"] != static["id"])
    start = dt.date.today() + dt.timedelta(days=200)
    end = start + dt.timedelta(days=29)
    engine.place_booking_hold("PRB-HOLD-1", static, "CUST-A", start, end, 100000.0)
    try:
        engine.place_booking_hold("PRB-HOLD-2", static, "CUST-B", start + dt.timedelta(days=10), end + dt.timedelta(days=10), 100000.0)
    except ValueError:
        pass
    else:
        raise CheckFailed("an overlapping hold on the same static face was accepted")
    engine.add_maintenance_block(other["id"], start, end, "Probe structural inspection")
    ensure(engine.check_asset_availability(other, start, end)["available"] is False, "maintenance block did not make the face unavailable")
    released = engine.release_expired_holds(now=dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=2))
    ensure(released >= 1, "expired hold was not released")
    ensure(engine.check_asset_availability(static, start, end)["available"] is True, "dates stayed blocked after the hold expired")
    return "overlap rejected, maintenance block enforced, expired hold released and dates freed"


@probe("led_slot_capacity")
def p_led_slot_capacity(ctx: Context) -> str:
    kernel = ctx.kernel()
    led = next(item for item in kernel.inventory if item.get("format_code") == "LED")
    start = dt.date.today() + dt.timedelta(days=220)
    end = start + dt.timedelta(days=30)
    capacity = kernel.booking_engine.led_engine.get_capacity_for_dates(led["id"], start, end)
    total = capacity["available_slots"] + capacity["booked_slots"]
    kernel.booking_engine.place_booking_hold("PRB-LED-1", led, "CUST-A", start, end, 100000.0, slots_requested=total - 1)
    after = kernel.booking_engine.led_engine.get_capacity_for_dates(led["id"], start, end)
    ensure(after["available_slots"] == 1, f"expected 1 slot left, found {after['available_slots']}")
    try:
        kernel.booking_engine.place_booking_hold("PRB-LED-2", led, "CUST-B", start, end, 100000.0, slots_requested=2)
    except ValueError as exc:
        ensure("CAPACITY" in str(exc).upper(), f"unexpected rejection: {exc}")
    else:
        raise CheckFailed("LED reservation beyond capacity was accepted")
    kernel.booking_engine.place_booking_hold("PRB-LED-3", led, "CUST-C", start, end, 50000.0, slots_requested=1)
    return f"{total}-slot loop: partial reservations fill exactly to capacity and the overflow is rejected"


@probe("booking_transition_graph")
def p_booking_transition_graph(ctx: Context) -> str:
    ctx.backend()
    from app.services.booking_engine import ALLOWED_TRANSITIONS, VALID_BOOKING_STATUSES

    valid = set(VALID_BOOKING_STATUSES)
    ensure(set(ALLOWED_TRANSITIONS) == valid, f"statuses without a transition entry: {sorted(valid - set(ALLOWED_TRANSITIONS))}")
    for source, targets in ALLOWED_TRANSITIONS.items():
        unknown = set(targets) - valid
        ensure(not unknown, f"{source} → unknown status {sorted(unknown)}")
        ensure(source not in targets, f"{source} transitions to itself")
    for terminal in ("Completed", "Refunded"):
        ensure(ALLOWED_TRANSITIONS[terminal] == [], f"terminal status {terminal} has exits")
    seen, frontier = {"Draft"}, ["Draft"]
    while frontier:
        for nxt in ALLOWED_TRANSITIONS[frontier.pop()]:
            if nxt not in seen:
                seen.add(nxt)
                frontier.append(nxt)
    ensure({"Completed", "Refunded", "Cancelled"} <= seen, "Completed/Refunded/Cancelled not reachable from Draft")
    refund_entries = sorted(s for s, t in ALLOWED_TRANSITIONS.items() if "Refund Pending" in t)
    ensure(set(refund_entries) == {"Confirmed", "In Execution", "Cancelled"}, f"Refund Pending reachable from {refund_entries}")
    return f"{len(valid)} statuses, closed graph, terminal states sealed, refunds only from {', '.join(refund_entries)}"


@probe("campaign_order_transition_contract")
def p_campaign_order_transition_contract(ctx: Context) -> str:
    ctx.backend()
    import inspect

    from app.api.v1 import campaign_orders

    source = inspect.getsource(campaign_orders)
    pattern = re.search(r"status: str = Field\(pattern=r\"\^\(([A-Z_|]+)\)\$\"\)", source)
    ensure(pattern, "UpdateOrderStatus status pattern not found")
    accepted = set(pattern.group(1).split("|"))
    window_start = source.find('"REQUEST_RECEIVED": {')
    ensure(window_start >= 0, "campaign order transition map not found")
    transitions = dict(re.findall(r"\"([A-Z_]+)\": \{([^}]*)\}", source[window_start:window_start + 600]))
    reachable = {target.strip().strip('"') for targets in transitions.values() for target in targets.split(",") if target.strip()}
    used: Dict[str, str] = {}
    for path in [FRONTEND / "lib" / "api-client.ts", *sorted((FRONTEND / "components").rglob("*.tsx"))]:
        text = read(path)
        for match in re.finditer(r"status:\s*'([A-Z_]+)'", text):
            context = text[max(0, match.start() - 400):match.start()]
            if "campaign-orders" in context:
                used[match.group(1)] = f"{rel(path)}:{text.count(chr(10), 0, match.start()) + 1}"
    ensure(used, "no campaign-order status updates found in the frontend")
    for status, where in used.items():
        ensure(status in accepted, f"{where} sends status {status}, which PATCH /campaign-orders/{{id}}/status rejects")
        ensure(status in reachable, f"{where} sends status {status}, which no transition reaches")
    ensure("final_total_inr is None" in source, "QUOTATION_SENT no longer requires final_total_inr")
    return f"UI statuses {sorted(used)} are accepted and reachable; QUOTATION_SENT requires a final total"


@probe("active_banner_window")
def p_active_banner_window(ctx: Context) -> str:
    from app.models.entities import SalesBanner

    now = dt.datetime.utcnow()
    with ctx.sandbox() as box:
        creator = box.user("banner-owner@example.com", ["owner"])
        rows = {
            "live": ("Active", "homepage", now - dt.timedelta(days=1), now + dt.timedelta(days=1)),
            "open-ended": ("Active", "all-sites", None, None),
            "expired": ("Active", "homepage", now - dt.timedelta(days=9), now - dt.timedelta(days=1)),
            "future": ("Active", "homepage", now + dt.timedelta(days=2), None),
            "paused": ("Paused", "homepage", None, None),
            "other-surface": ("Active", "marketplace", None, None),
        }
        with box.Session() as session:
            for title, (state, placement, starts, ends) in rows.items():
                session.add(SalesBanner(title=title, location="Pune", image_url="https://cdn.example.com/b.jpg", placement=placement,
                                        status=state, starts_at=starts, ends_at=ends, created_by_id=creator))
            session.commit()
        shown = {row["title"] for row in _status(box.client.get("/api/v1/banners/active", params={"placement": "homepage"}), 200, "active banners")}
    ensure(shown == {"live", "open-ended"}, f"homepage showed {sorted(shown)}, expected only ['live', 'open-ended']")
    return "only Active, in-window banners for the placement (or all-sites) are public"


@probe("gst_place_of_supply_split")
def p_gst_place_of_supply_split(ctx: Context) -> str:
    kernel = ctx.kernel()
    from app.services.pricing_engine import calculate_quotation_pricing

    items = [{"service_key": "static_hoarding", "amount_inr": 100000.0}, {"service_key": "dooh_led", "amount_inr": 55555.55}]
    intra = kernel.gst_service.calculate_gst_line_items(items, place_of_supply_state_code="27")
    inter = kernel.gst_service.calculate_gst_line_items(items, place_of_supply_state_code="29")
    ensure(intra["igst_amount"] == 0 and abs(intra["cgst_amount"] - intra["sgst_amount"]) <= 0.01, f"intra-state split wrong: {intra}")
    ensure(inter["cgst_amount"] == inter["sgst_amount"] == 0 and inter["igst_amount"] > 0, f"inter-state split wrong: {inter}")
    ensure(round(intra["total_tax"], 2) == round(inter["total_tax"], 2), "intra and inter-state tax totals differ for the same basket")
    asset = [{"id": "X", "display_cost_pm": "123457", "duration_months": 1, "installation_cost": "1600", "printing_cost": "4800"}]
    quote_intra = calculate_quotation_pricing(asset, place_of_supply_state_code="27")
    quote_inter = calculate_quotation_pricing(asset, place_of_supply_state_code="07")
    ensure(quote_intra["igst_amount"] == 0 and quote_intra["cgst_amount"] + quote_intra["sgst_amount"] == quote_intra["gst_amount"], "pricing engine intra split wrong")
    ensure(quote_inter["cgst_amount"] == 0 and quote_inter["igst_amount"] == quote_inter["gst_amount"], "pricing engine inter split wrong")
    vendor_ui = read(FRONTEND / "components" / "portal" / "vendor-billing-estimate.tsx")
    customer_ui = read(FRONTEND / "components" / "billing" / "estimate-tool.tsx")
    for label, text in (("vendor estimate", vendor_ui), ("customer estimate tool", customer_ui)):
        ensure(all(token in text for token in ("CGST", "SGST", "IGST")), f"{label} does not render the CGST/SGST/IGST split")
    return "27→CGST+SGST, other states→IGST in GST service and pricing engine; both estimate UIs render the split"


@probe("sac_classification")
def p_sac_classification(ctx: Context) -> str:
    ctx.backend()
    from app.services.gst_billing_service import IndianGSTBillingService

    catalog = IndianGSTBillingService().hsn_sac_catalog
    ensure(catalog["static_hoarding"]["sac_code"] == "998366", f"static hoarding SAC is {catalog['static_hoarding']['sac_code']}, expected 998366")
    ensure(catalog["dooh_led"]["sac_code"] == "998366", f"DOOH LED SAC is {catalog['dooh_led']['sac_code']}, expected 998366")
    ensure(all(entry["sac_code"] != "998365" for entry in catalog.values()), "SAC 998365 (Internet advertising) is mapped to outdoor media")
    return "hoardings and DOOH → SAC 998366; " + ", ".join(f"{k}={v['sac_code']}@{v['gst_rate']:.0%}" for k, v in catalog.items())


@probe("gstin_validation")
def p_gstin_validation(ctx: Context) -> str:
    ctx.backend()
    from app.services.gst_billing_service import normalize_gstin

    ensure(normalize_gstin(" 27aapfu0939f1zv ") == "27AAPFU0939F1ZV", "valid GSTIN was not normalised")
    ensure(normalize_gstin("") == "", "blank GSTIN should be allowed")
    for bad in ("27AAPFU0939F1ZX", "00AAPFU0939F1ZV", "27AAPFU0939F1Z", "27FAKEGSTIN1234"):
        try:
            normalize_gstin(bad)
        except ValueError:
            continue
        raise CheckFailed(f"invalid GSTIN {bad} was accepted")
    form = read(FRONTEND / "app" / "auth" / "_components" / "AuthForm.tsx")
    ensure(form.count('name="gstin" maxLength={15}') == 2, "signup GSTIN inputs should be limited to 15 characters")
    return "format, state code and mod-36 check character enforced; signup inputs capped at 15 characters"


@probe("payment_ledger_signature")
def p_payment_ledger_signature(ctx: Context) -> str:
    ctx.backend()
    from app.core.config import settings
    from app.services.payment_service import RazorpayPaymentService

    service = RazorpayPaymentService()
    service.init_booking_ledger("PRB-PAY-1", 118000.0)
    order = service.create_order("PRB-PAY-1", 118000.0, "CUST-1", total_booking_payable=118000.0)
    signature = service.generate_payment_signature(order["order_id"], "pay_probe_1", secret=settings.RAZORPAY_KEY_SECRET)
    ensure(service.verify_payment(order["order_id"], "pay_probe_1", signature)["verified"] is True, "valid signature not verified")
    for label, call in (("replay", lambda: service.verify_payment(order["order_id"], "pay_probe_1", signature)),
                        ("tamper", lambda: service.verify_payment(service.create_order("PRB-PAY-2", 1000.0, "CUST-1")["order_id"], "pay_probe_2", "0" * 64))):
        try:
            call()
        except (ValueError, PermissionError):
            continue
        raise CheckFailed(f"payment {label} was accepted")
    body = b'{"event":"payment.captured"}'
    good = hmac.new(settings.RAZORPAY_WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()
    ensure(service.verify_webhook(body, good, "evt_probe_1") is True, "valid webhook rejected")
    for label, args in (("duplicate", (body, good, "evt_probe_1")), ("bad signature", (body, "0" * 64, "evt_probe_2"))):
        try:
            service.verify_webhook(*args)
        except (ValueError, PermissionError):
            continue
        raise CheckFailed(f"webhook {label} was accepted")
    return "signed payment verified; replay, tampered signature, duplicate and forged webhook rejected"


@probe("vendor_payout_honesty")
def p_vendor_payout_honesty(ctx: Context) -> str:
    with ctx.sandbox() as box:
        vendor = box.user("payout-vendor@example.com", ["vendor"], vendor_status="Approved")
        box.live_asset(vendor)
        data = _status(box.client.get("/api/v1/vendor/dashboard", headers=box.headers(vendor, "vendor", "APPROVED")), 200, "vendor dashboard")
    finance = data.get("finance", {})
    ensure(data.get("payout_ledger_configured") is False, "payout_ledger_configured must stay false until a payout ledger exists")
    ensure(finance.get("pending_payout_inr") is None and finance.get("completed_payout_inr") is None, f"payout figures were fabricated: {finance}")
    return "payout amounts are null and payout_ledger_configured=false (no ledger yet)"


@probe("vendor_dashboard_contract")
def p_vendor_dashboard_contract(ctx: Context) -> str:
    with ctx.sandbox() as box:
        vendor = box.user("kpi-vendor@example.com", ["vendor"], vendor_status="Approved")
        box.live_asset(vendor)
        headers = box.headers(vendor, "vendor", "APPROVED")
        data = _status(box.client.get("/api/v1/vendor/dashboard", headers=headers), 200, "vendor dashboard")
        vmap = _status(box.client.get("/api/v1/vendor/map", headers=headers), 200, "vendor map")
        pending = box.user("pending-vendor@example.com", ["vendor"], vendor_status="Pending Verification")
        refused = box.client.get("/api/v1/vendor/dashboard", headers=box.headers(pending, "vendor", "PENDING_APPROVAL"))
        ensure(refused.status_code == 403, f"pending vendor dashboard returned {refused.status_code}, expected 403")
    ensure(data["inventory"]["total"] == 1 and data["inventory"]["approved"] == 1, f"inventory KPIs wrong: {data['inventory']}")
    client_ts = FRONTEND / "lib" / "api-client.ts"
    notes = [_contract(data, client_ts, "VendorDashboardSnapshot", "GET /vendor/dashboard"),
             _contract(vmap, client_ts, "VendorMapSnapshot", "GET /vendor/map")]
    return "; ".join(notes) + "; pending vendors refused"


@probe("notification_fanout")
def p_notification_fanout(ctx: Context) -> str:
    from app.services.notifications import notify_roles, notify_user

    with ctx.sandbox() as box:
        sales_a = box.user("sales-a@example.com", ["sales_manager"])
        sales_b = box.user("sales-b@example.com", ["sales_executive"])
        outsider = box.user("outsider@example.com", ["customer"])
        with box.Session() as session:
            sent = notify_roles(session, {"sales_manager", "sales_executive"}, event_type="probe", title="Renewal due", body="Campaign renewal")
            notify_user(session, outsider, event_type="probe", title="Booking alert", body="Personal alert")
            session.commit()
        ensure(sent == 2, f"role fan-out reached {sent} accounts, expected 2")
        inbox_a = _status(box.client.get("/api/v1/notifications/mine", headers=box.headers(sales_a, "sales_manager")), 200, "sales inbox")
        inbox_out = _status(box.client.get("/api/v1/notifications/mine", headers=box.headers(outsider, "customer")), 200, "customer inbox")
        ensure([i["title"] for i in inbox_a["items"]] == ["Renewal due"], f"sales inbox: {inbox_a}")
        ensure([i["title"] for i in inbox_out["items"]] == ["Booking alert"], f"customer inbox leaked items: {inbox_out}")
        foreign = inbox_a["items"][0]["id"]
        stolen = box.client.patch(f"/api/v1/notifications/mine/{foreign}/read", headers=box.headers(sales_b, "sales_executive"), json={})
        sales_b_inbox = _status(box.client.get("/api/v1/notifications/mine", headers=box.headers(sales_b, "sales_executive")), 200, "inbox b")
        own_id = sales_b_inbox["items"][0]["id"]
        ensure(stolen.status_code in (403, 404) or foreign == own_id, f"marking another user's notification returned {stolen.status_code}")
        marked = _status(box.client.patch(f"/api/v1/notifications/mine/{own_id}/read", headers=box.headers(sales_b, "sales_executive"), json={}), 200, "mark own read")
        ensure(marked.get("is_read") is True, "notification not marked read")
    return "role fan-out reaches exactly the role holders; inboxes isolated; only the recipient can mark read"


@probe("whatsapp_webhook_signature")
def p_whatsapp_webhook_signature(ctx: Context) -> str:
    ctx.backend()
    from app.services.messaging_service import MessagingAutomationService

    secret = "probe-app-secret"
    service = MessagingAutomationService(whatsapp_app_secret=secret)
    body = b'{"entry":[{"changes":[]}]}'
    good = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    ensure(service.verify_whatsapp_webhook_signature(body, good) is True, "valid Meta signature rejected")
    for bad in ("sha256=" + "0" * 64, good.replace("sha256=", "")):
        try:
            service.verify_whatsapp_webhook_signature(body, bad)
        except PermissionError:
            continue
        raise CheckFailed("forged WhatsApp webhook signature accepted")
    return "X-Hub-Signature-256 verified; forged and unprefixed signatures rejected"


@probe("review_rules")
def p_review_rules(ctx: Context) -> str:
    kernel = ctx.kernel()
    asset = kernel.inventory[0]
    service = kernel.review_service
    base = {"asset": asset, "customer_name": "Probe Customer", "visibility_rating": 5, "mounting_quality_rating": 4, "title": "Good", "comment": "Clear site"}
    completed = {"id": "BKG-R1", "booking_id": "BKG-R1", "customer_id": "C1", "status": "Completed", "asset_id": asset["id"]}
    cases = [("other customer", dict(booking=completed, customer_id="C2", rating=5), PermissionError),
             ("not completed", dict(booking={**completed, "id": "BKG-R2", "booking_id": "BKG-R2", "status": "In Execution"}, customer_id="C1", rating=5), ValueError),
             ("rating 6", dict(booking={**completed, "id": "BKG-R3", "booking_id": "BKG-R3"}, customer_id="C1", rating=6), ValueError)]
    for label, kwargs, error in cases:
        try:
            service.submit_completed_order_review(**base, **kwargs)
        except error:
            continue
        raise CheckFailed(f"review with {label} was accepted")
    review = service.submit_completed_order_review(**base, booking=completed, customer_id="C1", rating=5)
    ensure(review.get("id"), "valid review not stored")
    try:
        service.submit_completed_order_review(**base, booking=completed, customer_id="C1", rating=4)
    except ValueError:
        pass
    else:
        raise CheckFailed("duplicate review for the same booking was accepted")
    return "tenant, completion, rating-range and duplicate rules enforced; valid review accepted"


# ── staff division ────────────────────────────────────────────────────────────────────────
@probe("staff_workspace_permissions")
def p_staff_workspace_permissions(ctx: Context) -> str:
    from app.core.security import ROLE_PERMISSIONS

    with ctx.sandbox() as box:
        results = {}
        for role in ("installation_staff", "sales_manager", "finance_manager"):
            uid = box.user(f"{role.replace('_', '-')}@example.com", [role])
            data = _status(box.client.get("/api/v1/staff/workspace", headers=box.headers(uid, role)), 200, f"{role} workspace")
            ensure(set(data["permissions"]) == set(ROLE_PERMISSIONS[role]), f"{role} workspace permissions differ from the server matrix")
            results[role] = {queue["key"] for queue in data["queues"]}
            if role == "installation_staff":
                ensure(data["finance_access"] is False, "installation staff were given finance access")
        customer = box.user("ws-customer@example.com", ["customer"])
        denied = box.client.get("/api/v1/staff/workspace", headers=box.headers(customer, "customer"))
        ensure(denied.status_code == 403, f"customer reached the staff workspace ({denied.status_code})")
        _contract(data, FRONTEND / "lib" / "api-client.ts", "StaffWorkspaceSnapshot", "GET /staff/workspace")
    ensure(results["installation_staff"] != results["sales_manager"], "installation staff and sales managers see identical queues")
    return "queues follow the permission matrix per role (" + "; ".join(f"{k}: {sorted(v) or 'none'}" for k, v in results.items()) + "); customers refused"


@probe("field_role_permissions")
def p_field_role_permissions(ctx: Context) -> str:
    ctx.backend()
    from app.core.security import ROLE_PERMISSIONS, check_permission

    ensure(set(ROLE_PERMISSIONS["installation_staff"]) == {"view:campaigns", "upload:proof_of_display"}, f"installation_staff permissions: {ROLE_PERMISSIONS['installation_staff']}")
    ensure(check_permission("led_operations_manager", "manage:led_slots"), "led_operations_manager cannot manage LED slots")
    money = ("manage:payments", "manage:invoices", "manage:refunds")
    for role in ("installation_staff", "led_operations_manager", "inventory_manager", "campaign_manager"):
        leaked = [perm for perm in money if check_permission(role, perm)]
        ensure(not leaked, f"field role {role} holds money permissions {leaked}")
    return "installers: proof upload + campaign view only; LED ops manage slots; no field role touches payments, invoices or refunds"


@probe("qr_scan_contract")
def p_qr_scan_contract(ctx: Context) -> str:
    with ctx.sandbox() as box:
        kernel_asset = json.loads(read(BACKEND / "app" / "seed_data.json"))[0]["id"]
        data = _status(box.client.get(f"/api/v1/qr/{kernel_asset}"), 200, f"GET /qr/{kernel_asset}")
        missing = box.client.get("/api/v1/qr/DA-UNKNOWN-0000")
        ensure(missing.status_code == 404, f"unknown QR returned {missing.status_code}, expected 404")
    note = _contract(data, FRONTEND / "components" / "marketplace" / "scan-to-book.tsx", "ScanResult", f"GET /qr/{kernel_asset}")
    ensure(data["id"] == kernel_asset, "QR resolved to a different asset")
    return note + "; unknown code → 404"


@probe("automation_cycle")
def p_automation_cycle(ctx: Context) -> str:
    kernel = ctx.kernel()
    from app.workers.automation_tasks import ProductionAutomationWorker

    worker = ProductionAutomationWorker(kernel)
    result = worker.run_full_automation_cycle()
    ensure(isinstance(result, dict) and result, "automation cycle returned nothing")
    led_ids = [item["id"] for item in kernel.inventory if item.get("is_digital") or item.get("format_code") == "LED"]
    screens = kernel.booking_engine.led_engine
    day = dt.date.today() + dt.timedelta(days=1)
    unconfigured = []
    for asset_id in led_ids:
        try:
            capacity = screens.get_capacity_for_dates(asset_id, day, day)
        except (KeyError, ValueError):
            unconfigured.append(asset_id)
            continue
        if capacity.get("available_slots", 0) + capacity.get("booked_slots", 0) <= 0:
            unconfigured.append(asset_id)
    ensure(led_ids and not unconfigured, f"LED assets without screen capacity: {unconfigured[:6]}")
    return f"full automation cycle ran ({', '.join(sorted(result))}); all {len(led_ids)} LED assets have screen capacity"


@probe("issue_intake_flow")
def p_issue_intake_flow(ctx: Context) -> str:
    from sqlalchemy import func, select

    from app.models.entities import Notification

    with ctx.sandbox() as box:
        reporter = box.user("issue-customer@example.com", ["customer"])
        owner = box.user("issue-owner@example.com", ["owner"])
        developer = box.user("issue-dev@example.com", ["developer"])
        created = _status(box.client.post("/api/v1/developer/issues", headers=box.headers(reporter, "customer"), json={
            "title": "Hoarding light flicker", "description": "Night illumination flickers on the Baner face.", "page_url": "/customer-portal",
            "severity": "high", "request_id": "probe-req-1"}), 201, "file issue")
        issue_id = created.get("id")
        ensure(issue_id, f"issue response has no id: {created}")
        with box.Session() as session:
            notified = session.scalar(select(func.count(Notification.id)).where(Notification.user_id.in_([owner, developer])))
        ensure(notified >= 2, f"owner/developer notifications: {notified}")
        denied = box.client.get("/api/v1/developer/issues", headers=box.headers(reporter, "customer"))
        ensure(denied.status_code == 403, f"customer listed the developer issue queue ({denied.status_code})")
        dev_headers = box.headers(developer, "developer")
        queue = _status(box.client.get("/api/v1/developer/issues", headers=dev_headers), 200, "developer issue queue")
        ensure(any(row.get("id") == issue_id for row in queue), "filed issue missing from the triage queue")
        resolved = _status(box.client.patch(f"/api/v1/developer/issues/{issue_id}", headers=dev_headers, json={"status": "resolved"}), 200, "resolve issue")
        ensure(resolved.get("status") == "resolved", f"issue status after resolve: {resolved.get('status')}")
    return "issue filed (201) → owner+developer notified → queue restricted → resolved by developer"


@probe("hold_expiry_reaper")
def p_hold_expiry_reaper(ctx: Context) -> str:
    from sqlalchemy import select

    from app.models.entities import Booking, BookingStatusHistory, Quotation
    from app.workers import worker

    with ctx.sandbox() as box:
        customer = box.user("reaper-customer@example.com", ["customer"])
        vendor = box.user("reaper-vendor@example.com", ["vendor"], vendor_status="Approved")
        asset_id = box.live_asset(vendor)
        now = dt.datetime.utcnow()
        with box.Session() as session:
            quote = Quotation(quotation_number="Q-REAPER", customer_id=customer, subtotal_display=1000, installation_total=0, printing_total=0,
                              platform_commission=80, taxable_amount=1080, gst_amount=194.4, grand_total=1274.4, valid_until=dt.date.today())
            session.add(quote)
            session.flush()
            for code, expires in (("BKG-EXPIRED", now - dt.timedelta(minutes=5)), ("BKG-LIVE", now + dt.timedelta(hours=3))):
                session.add(Booking(booking_code=code, quotation_id=quote.id, customer_id=customer, asset_id=asset_id,
                                    start_date=dt.date.today() + dt.timedelta(days=30), end_date=dt.date.today() + dt.timedelta(days=60),
                                    status="Payment Pending", hold_expires_at=expires, total_payable=1274.4))
            session.commit()
        original = worker.SessionLocal
        worker.SessionLocal = box.Session
        try:
            released = worker.release_expired_booking_holds(now=now)
        finally:
            worker.SessionLocal = original
        with box.Session() as session:
            states = {row.booking_code: row.status for row in session.scalars(select(Booking))}
            history = session.scalars(select(BookingStatusHistory)).all()
    ensure(released == 1, f"worker released {released} holds, expected 1")
    ensure(states == {"BKG-EXPIRED": "Cancelled", "BKG-LIVE": "Payment Pending"}, f"booking states after reaper: {states}")
    ensure(len(history) == 1 and history[0].to_status == "Cancelled", "release was not recorded in booking_status_history")
    return "expired hold cancelled with history; live payment-review hold untouched"


@probe("enquiry_attribution_guard")
def p_enquiry_attribution_guard(ctx: Context) -> str:
    from sqlalchemy import select

    from app.models.entities import Enquiry

    with ctx.sandbox() as box:
        public = _status(box.client.post("/api/v1/enquiries", json={
            "contact_name": "Asha Kulkarni", "contact_email": "asha@example.com", "contact_phone": "+919876500001",
            "company_name": "Asha Foods", "message": "Need Baner hoardings in January"}), 201, "public enquiry")
        seller = box.user("enquiry-seller@example.com", ["sales_executive"])
        decoy = box.user("enquiry-decoy@example.com", ["sales_manager"])
        manual = _status(box.client.post("/api/v1/enquiries/manual", headers=box.headers(seller, "sales_executive"), json={
            "contact_name": "Rahul Deshmukh", "contact_email": "rahul@example.com", "contact_phone": "+919876500002",
            "message": "Walk-in lead", "created_by_user_id": decoy, "created_by_role": "owner", "source": "public"}), 201, "manual enquiry")
        customer = box.user("enquiry-customer@example.com", ["customer"])
        denied = box.client.post("/api/v1/enquiries/manual", headers=box.headers(customer, "customer"), json={
            "contact_name": "X Y", "contact_email": "xy@example.com", "contact_phone": "+919876500003"})
        ensure(denied.status_code == 403, f"customer created a manual staff enquiry ({denied.status_code})")
        with box.Session() as session:
            rows = {row.enquiry_code: row for row in session.scalars(select(Enquiry))}
    public_row, manual_row = rows[public["enquiry_code"]], rows[manual["enquiry_code"]]
    ensure(public_row.source == "public", f"public enquiry source={public_row.source}")
    ensure(manual_row.source == "staff_manual", f"manual enquiry source={manual_row.source}")
    ensure(manual_row.created_by_user_id == seller and manual_row.created_by_role == "sales_executive",
           f"manual enquiry attributed to user {manual_row.created_by_user_id}/{manual_row.created_by_role}, expected {seller}/sales_executive")
    return "public lead saved as source=public; manual lead attributed from the session (spoofed fields ignored); customers refused"


@probe("customer_scope_isolation")
def p_customer_scope_isolation(ctx: Context) -> str:
    with ctx.sandbox() as box:
        customer = box.user("concierge-customer@example.com", ["customer"])
        other = box.user("concierge-other@example.com", ["customer"])
        vendor = box.user("concierge-vendor@example.com", ["vendor"], vendor_status="Approved")
        headers = box.headers(customer, "customer")
        profile = _status(box.client.get("/api/v1/customer/profile", headers=headers), 200, "customer profile")
        _contract(profile, FRONTEND / "lib" / "api-client.ts", "CustomerProfile", "GET /customer/profile")
        ensure(_status(box.client.get("/api/v1/campaign-orders/mine", headers=headers), 200, "my orders") == [], "new customer sees orders")
        ensure(_status(box.client.get("/api/v1/bookings/mine", headers=box.headers(other, "customer")), 200, "other bookings") == [], "isolation leak")
        for path in ("/api/v1/customer/profile", "/api/v1/campaign-orders/mine", "/api/v1/bookings/mine"):
            response = box.client.get(path, headers=box.headers(vendor, "vendor", "APPROVED"))
            ensure(response.status_code == 403, f"vendor reached {path} ({response.status_code})")
    return "customer endpoints return the caller's own data and refuse vendor scope (403)"


@probe("ai_planner_budget")
def p_ai_planner_budget(ctx: Context) -> str:
    kernel = ctx.kernel()
    from app.services.pricing_engine import calculate_quotation_pricing

    approved = {item["id"] for item in kernel.inventory if item.get("status") == "Approved"}
    checked = 0
    for budget in (75000, 250000, 600000, 2500000):
        for kwargs in ({}, {"media_preference": "led"}, {"media_preference": "static"}, {"preferred_areas": ["Baner", "Kothrud"]}):
            plan = kernel.ai_planner.recommend_shortlist(budget_inr=budget, duration_months=1, **kwargs)
            picks = plan.get("shortlist", [])
            ensure(all(item["id"] in approved for item in picks), f"planner picked unapproved inventory for {kwargs}")
            ensure("estimated_media_spend_inr" in plan, f"planner response lacks estimated_media_spend_inr: {sorted(plan)}")
            spend = plan["estimated_media_spend_inr"]
            recomputed = sum(item["display_cost_pm"] + item["installation_cost"] + item["printing_cost"] for item in picks)
            ensure(abs(spend - recomputed) <= 0.01, f"planner reports {spend} but its picks cost {recomputed} ({kwargs})")
            if picks:
                all_in = calculate_quotation_pricing([{**item, "duration_months": 1} for item in picks])["grand_total"]
                ensure(plan.get("estimated_all_in_inr") == all_in, f"planner all-in {plan.get('estimated_all_in_inr')} ≠ quote {all_in} ({kwargs})")
                ensure(all_in <= budget + 0.01, f"plan costs {all_in} all-in (commission + GST) on a {budget} budget ({kwargs})")
            ensure(plan.get("recommended_count") == len(picks), "recommended_count does not match the shortlist")
            checked += 1
    return f"{checked} plans: approved inventory only; reported spend matches picks; all-in quote (commission + GST) within budget"


@probe("gst_document_sequence")
def p_gst_document_sequence(ctx: Context) -> str:
    kernel = ctx.kernel()
    service = kernel.gst_service
    tax = service.calculate_gst_line_items([{"service_key": "static_hoarding", "amount_inr": 1000.0}])
    numbers: List[str] = []
    lock = threading.Lock()

    def issue(index: int) -> None:
        doc = service.issue_document("GST Tax Invoice", {"id": f"C{index}", "full_name": "Probe"}, f"BKG-{index}", tax)
        with lock:
            numbers.append(doc["document_number"])

    threads = [threading.Thread(target=issue, args=(i,)) for i in range(40)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    sequence = sorted(int(number.rsplit("/", 1)[1]) for number in numbers)
    ensure(len(set(numbers)) == 40 and sequence == list(range(1, 41)), f"invoice numbers not unique and gap-free: {sorted(numbers)[:5]}…")
    try:
        service.modify_or_delete_invoice(numbers[0], {"role": "finance_manager"})
    except PermissionError:
        pass
    else:
        raise CheckFailed("an issued GST tax invoice could be modified")
    return "40 concurrent invoices numbered 0001–0040 without gaps; issued invoices immutable"


@probe("public_reviews_summary")
def p_public_reviews_summary(ctx: Context) -> str:
    with ctx.sandbox() as box:
        data = _status(box.client.get("/api/v1/reviews"), 200, "GET /reviews")
    ensure(isinstance(data, dict), "review summary is not an object")
    numbers = {k: v for k, v in data.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
    ensure(all(v >= 0 for v in numbers.values()), f"negative review figures: {numbers}")
    count_key = next((k for k in ("total_reviews", "review_count", "count") if k in data), None)
    if count_key and data[count_key] == 0:
        ensure(not data.get("reviews"), "summary lists reviews while reporting zero")
    return "public review summary shape OK: " + ", ".join(f"{k}={v}" for k, v in sorted(numbers.items()))


# ── owner division ────────────────────────────────────────────────────────────────────────
@probe("owner_dashboard_contract")
def p_owner_dashboard_contract(ctx: Context) -> str:
    with ctx.sandbox() as box:
        owner = box.user("dash-owner@example.com", ["owner"])
        headers = box.headers(owner, "owner")
        notes = []
        for period in ("all", "week", "month", "quarter", "year"):
            data = _status(box.client.get("/api/v1/owner/dashboard", params={"period": period}, headers=headers), 200, f"owner dashboard {period}")
            notes.append(_contract(data, FRONTEND / "lib" / "api-client.ts", "OwnerDashboardSnapshot", f"period={period}"))
            ensure(data["sales"]["realized_net_sales_inr"] == 0, f"empty database reports sales for {period}")
        bad = box.client.get("/api/v1/owner/dashboard", params={"period": "decade"}, headers=headers)
        ensure(bad.status_code in (400, 422), f"invalid period returned {bad.status_code}")
        seller = box.user("dash-sales@example.com", ["sales_executive"])
        denied = box.client.get("/api/v1/owner/dashboard", headers=box.headers(seller, "sales_executive"))
        ensure(denied.status_code == 403, f"sales executive reached the owner dashboard ({denied.status_code})")
        area = _status(box.client.get("/api/v1/owner/area-sales", headers=headers), 200, "area sales")
        ensure(isinstance(area, (list, dict)), "area sales payload malformed")
    return notes[0].split(";")[0] + " for all 5 periods; zero sales on an empty ledger; invalid period and non-owner refused"


@probe("health_readiness_metrics")
def p_health_readiness_metrics(ctx: Context) -> str:
    with ctx.sandbox() as box:
        health = _status(box.client.get("/api/v1/health"), 200, "health")
        ready = _status(box.client.get("/api/v1/ready"), 200, "ready")
        metrics = box.client.get("/metrics")
    ensure(health == {"status": "healthy"}, f"health payload: {health}")
    ensure(ready.get("checks", {}).get("database") == "ok", f"ready payload: {ready}")
    ensure(metrics.status_code == 200 and "# TYPE" in metrics.text, "/metrics is not Prometheus text")
    nginx = read(ROOT / "infrastructure" / "docker" / "nginx.conf")
    ensure(re.search(r"location = /metrics \{[^}]*deny all;", nginx, re.S), "nginx does not restrict /metrics")
    return "liveness/readiness/metrics respond; Nginx restricts /metrics"


@probe("owner_monitoring_contract")
def p_owner_monitoring_contract(ctx: Context) -> str:
    with ctx.sandbox() as box:
        owner = box.user("monitor-owner@example.com", ["owner"])
        data = _status(box.client.get("/api/v1/owner/monitoring", headers=box.headers(owner, "owner")), 200, "owner monitoring")
        staff = box.user("monitor-staff@example.com", ["customer_support"])
        denied = box.client.get("/api/v1/owner/monitoring", headers=box.headers(staff, "customer_support"))
        ensure(denied.status_code == 403, f"customer support reached owner monitoring ({denied.status_code})")
    return _contract(data, FRONTEND / "lib" / "api-client.ts", "OwnerMonitoringSnapshot", "GET /owner/monitoring") + "; non-owner refused"


@probe("owner_vendor_decision")
def p_owner_vendor_decision(ctx: Context) -> str:
    from app.models.entities import VendorProfile
    from sqlalchemy import select

    with ctx.sandbox() as box:
        applicant = box.user("kyc-applicant@example.com", ["vendor"], vendor_status="Pending Verification")
        seller = box.user("kyc-seller@example.com", ["sales_executive"])
        manager = box.user("kyc-manager@example.com", ["vendor_manager"])
        denied = box.client.patch(f"/api/v1/owner/vendors/{applicant}/decision", headers=box.headers(seller, "sales_executive"), json={"decision": "Approved"})
        ensure(denied.status_code == 403, f"sales executive decided a vendor application ({denied.status_code})")
        queue = _status(box.client.get("/api/v1/owner/vendors/pending", headers=box.headers(manager, "vendor_manager")), 200, "pending vendors")
        ensure(any(row["user_id"] == applicant for row in queue), "applicant missing from the pending queue")
        _status(box.client.patch(f"/api/v1/owner/vendors/{applicant}/decision", headers=box.headers(manager, "vendor_manager"), json={"decision": "Approved"}), 200, "approve vendor")
        with box.Session() as session:
            status = session.scalar(select(VendorProfile.verification_status).where(VendorProfile.user_id == applicant))
        ensure(status == "Approved", f"vendor status after approval: {status}")
        assets = box.client.get("/api/v1/owner/media-assets/pending", headers=box.headers(seller, "sales_executive"))
        ensure(assets.status_code == 403, f"sales executive read the listing approval queue ({assets.status_code})")
    return "verify:vendors required (sales executive 403, vendor manager approves); listing queue needs manage:inventory"


@probe("commission_policy")
def p_commission_policy(ctx: Context) -> str:
    ctx.backend()
    from app.core.config import settings
    from app.services.pricing_engine import calculate_quotation_pricing

    ensure(0 <= settings.PLATFORM_COMMISSION_RATE <= 1, "PLATFORM_COMMISSION_RATE outside 0–1")
    base = {"id": "C", "display_cost_pm": "100000", "duration_months": 1, "installation_cost": "0", "printing_cost": "0"}
    plain = calculate_quotation_pricing([base])
    loaded = calculate_quotation_pricing([{**base, "installation_cost": "50000", "printing_cost": "50000"}], additional_services_inr="25000")
    ensure(plain["platform_commission"] == loaded["platform_commission"], "commission is charged on installation/printing/services")
    double = calculate_quotation_pricing([{**base, "display_cost_pm": "200000"}])
    ensure(abs(double["platform_commission"] - 2 * plain["platform_commission"]) <= 0.01, "commission is not linear in media value")
    for rate in ("1.5", "-0.1", "NaN"):
        try:
            calculate_quotation_pricing([base], commission_rate=rate)
        except ValueError:
            continue
        raise CheckFailed(f"commission rate {rate} was accepted")
    return f"commission {settings.PLATFORM_COMMISSION_RATE:.0%} of media value only, linear, out-of-range rates rejected"


@probe("payment_review_permissions")
def p_payment_review_permissions(ctx: Context) -> str:
    from app.core.security import ROLE_PERMISSIONS

    holders = sorted(role for role, perms in ROLE_PERMISSIONS.items() if "manage:payments" in perms)
    ensure(set(holders) <= {"owner", "finance_manager", "accounts_executive", "admin", "finance_employee"}, f"unexpected manage:payments holders: {holders}")
    with ctx.sandbox() as box:
        seller = box.user("treasury-seller@example.com", ["sales_executive"])
        finance = box.user("treasury-finance@example.com", ["finance_manager"])
        denied = box.client.get("/api/v1/campaign-orders/payment-review", headers=box.headers(seller, "sales_executive"))
        ensure(denied.status_code == 403, f"sales executive read the payment-review queue ({denied.status_code})")
        _status(box.client.get("/api/v1/campaign-orders/payment-review", headers=box.headers(finance, "finance_manager")), 200, "finance queue")
    vendor_api = read(BACKEND / "app" / "api" / "v1" / "vendor.py")
    ensure("admin_approved=False" in vendor_api.replace(" ", "") or "admin_approved=False" in vendor_api, "new proofs are not stored as unapproved")
    return f"manage:payments holders: {', '.join(holders)}; sales refused, finance allowed; new proofs await approval"


@probe("refund_guard")
def p_refund_guard(ctx: Context) -> str:
    ctx.backend()
    from app.core.config import settings
    from app.services.payment_service import RazorpayPaymentService

    service = RazorpayPaymentService()
    service.init_booking_ledger("PRB-RF-1", 10000.0)
    order = service.create_order("PRB-RF-1", 10000.0, "CUST-1", total_booking_payable=10000.0)
    service.verify_payment(order["order_id"], "pay_rf_1", service.generate_payment_signature(order["order_id"], "pay_rf_1", secret=settings.RAZORPAY_KEY_SECRET))
    partial = service.initiate_refund("pay_rf_1", 4000.0, "Partial cancellation")
    ensure(partial["status"] == "Refund Pending", "partial refund not recorded")
    for label, args in (("over-refund", ("pay_rf_1", 6000.01, "Too much")), ("unknown payment", ("pay_missing", 1.0, "?")), ("zero", ("pay_rf_1", 0, "zero"))):
        try:
            service.initiate_refund(*args)
        except ValueError:
            continue
        raise CheckFailed(f"{label} refund was accepted")
    service.initiate_refund("pay_rf_1", 6000.0, "Remainder")
    return "₹4,000 + ₹6,000 refunds against ₹10,000 accepted; over-refund, unknown payment and zero refunds rejected"


@probe("gst_ledger_reconciliation")
def p_gst_ledger_reconciliation(ctx: Context) -> str:
    kernel = ctx.kernel()
    rng = random.Random(9083)
    keys = list(kernel.gst_service.hsn_sac_catalog)
    for sample in range(300):
        items = [{"service_key": rng.choice(keys), "amount_inr": round(rng.uniform(1, 500000), 2)} for _ in range(rng.randint(1, 6))]
        state = rng.choice(["27", "27", "29", "07", "33"])
        result = kernel.gst_service.calculate_gst_line_items(items, place_of_supply_state_code=state, discount_inr=round(rng.uniform(0, 500), 2),
                                                             tax_inclusive=rng.random() < 0.3)
        tax = round(result["cgst_amount"] + result["sgst_amount"] + result["igst_amount"] + result["cess_amount"], 2)
        ensure(abs(tax - result["total_tax"]) < 0.005, f"sample {sample}: components {tax} ≠ total_tax {result['total_tax']}")
        ensure(abs(result["taxable_value"] + result["total_tax"] - result["grand_total"]) < 0.005, f"sample {sample}: taxable+tax ≠ grand total")
        line_sum = round(sum(line["line_total"] for line in result["lines"]), 2)
        ensure(abs(line_sum - result["grand_total"]) <= 0.01 * len(result["lines"]), f"sample {sample}: line totals {line_sum} ≠ {result['grand_total']}")
        if state == "27":
            ensure(result["igst_amount"] == 0, f"sample {sample}: IGST on intra-state supply")
        else:
            ensure(result["cgst_amount"] == result["sgst_amount"] == 0, f"sample {sample}: CGST/SGST on inter-state supply")
    return "300 random baskets (inclusive/exclusive, discounts, 5 states) reconcile line→document to the paisa"


@probe("inventory_geo_coverage")
def p_inventory_geo_coverage(ctx: Context) -> str:
    records = json.loads(read(BACKEND / "app" / "seed_data.json"))
    outside = [row["id"] for row in records if not (18.30 <= float(row["lat"]) <= 18.85 and 73.60 <= float(row["lng"]) <= 74.20)]
    ensure(not outside, f"{len(outside)} assets fall outside the Pune metropolitan box: {outside[:6]}")
    areas: Dict[str, int] = {}
    for row in records:
        areas[row["area"]] = areas.get(row["area"], 0) + 1
    with ctx.sandbox() as box:
        pins = _status(box.client.get("/api/v1/map/pins"), 200, "map pins")
        status = _status(box.client.get("/api/v1/map/status"), 200, "map status")
        inventory = _status(box.client.get("/api/v1/inventory", params={"limit": 100}), 200, "inventory")
    pin_rows = pins.get("pins") or pins.get("items") or pins.get("points") or (pins if isinstance(pins, list) else [])
    ensure(len(pin_rows) >= 1, f"map pins payload has no pins: {str(pins)[:200]}")
    ensure(isinstance(status, dict), "map status payload malformed")
    top = ", ".join(f"{name} {count}" for name, count in sorted(areas.items(), key=lambda kv: -kv[1])[:5])
    return f"all {len(records)} coordinates inside Pune; {len(areas)} areas (top: {top}); {len(pin_rows)} map pins vs {inventory['total']} public listings"


@probe("route_auth_sweep")
def p_route_auth_sweep(ctx: Context) -> str:
    backend = ctx.backend()
    from app.core.dependencies import get_current_active_user

    def depends_on_session(dependant) -> bool:
        for dep in dependant.dependencies:
            if dep.call is get_current_active_user or depends_on_session(dep):
                return True
        return False

    unprotected = []
    for route in backend.routes:
        for method in route.methods - {"HEAD", "OPTIONS"}:
            if (method, route.path) not in PUBLIC_ROUTES and not depends_on_session(route.dependant):
                unprotected.append(f"{method} {route.path}")
    ensure(not unprotected, "routes reachable without a session and not on the public allowlist: " + ", ".join(sorted(unprotected)))
    stale = sorted(f"{m} {p}" for m, p in PUBLIC_ROUTES if not backend.has(m, p) and p != "/metrics")
    ensure(not stale, f"public allowlist names unregistered routes: {stale}")
    rejected = 0
    with ctx.sandbox() as box:
        for route in backend.routes:
            for method in sorted(route.methods - {"HEAD", "OPTIONS"}):
                if (method, route.path) in PUBLIC_ROUTES:
                    continue
                url = re.sub(r"\{[^}]+\}", "1", route.path)
                response = box.client.request(method, url, json={} if method in ("POST", "PUT", "PATCH") else None)
                ensure(response.status_code == 401, f"anonymous {method} {route.path} returned {response.status_code}, expected 401")
                rejected += 1
    return f"{rejected} protected operations reject anonymous calls with 401; {len(PUBLIC_ROUTES)} allowlisted public operations"


@probe("security_checklist_parity")
def p_security_checklist_parity(ctx: Context) -> str:
    ctx.backend()
    import inspect

    from app.core import security
    from app.core.config import Settings

    doc = read(ROOT / "docs" / "architecture" / "SECURITY_CHECKLIST.md")
    access_max = Settings.model_fields["ACCESS_TOKEN_EXPIRE_MINUTES"].metadata
    access_le = next((getattr(m, "le") for m in access_max if hasattr(m, "le")), None)
    refresh_le = next((getattr(m, "le") for m in Settings.model_fields["REFRESH_TOKEN_EXPIRE_DAYS"].metadata if hasattr(m, "le")), None)
    iterations = re.search(r"pbkdf2_hmac\(.*?,\s*(\d{4,})\)", inspect.getsource(security.hash_password), re.S)
    ensure(iterations, "PBKDF2 iteration count not found in hash_password")
    claims = {f"**{access_le} minutes**": "access token lifetime", f"**{refresh_le} days**": "refresh token lifetime",
              f"**{int(iterations.group(1)):,} iterations**": "PBKDF2 iterations"}
    for needle, label in claims.items():
        ensure(needle in doc, f"SECURITY_CHECKLIST.md does not state the real {label} ({needle})")
    missing_roles = [role for role in security.STAFF_ROLES if f"`{role}`" not in doc]
    ensure(not missing_roles, f"SECURITY_CHECKLIST.md omits staff roles: {missing_roles}")
    ensure(len(security.STAFF_ROLES) == 11, f"{len(security.STAFF_ROLES)} staff roles in code; checklist documents 11")
    stale = [phrase for phrase in ("30 min", "Bcrypt", "bcrypt") if phrase in doc]
    ensure(not stale, f"checklist still contains stale claims: {stale}")
    return f"checklist matches code: access ≤{access_le} min, refresh ≤{refresh_le} d, PBKDF2 {int(iterations.group(1)):,}, 11 staff roles"


@probe("developer_role_guard")
def p_developer_role_guard(ctx: Context) -> str:
    with ctx.sandbox() as box:
        dev = box.user("guard-dev@example.com", ["developer"])
        target = box.user("guard-target@example.com", ["customer"])
        for name in ("owner", "developer", "sales_executive"):
            with box.Session() as session:
                box._role(session, name)
                session.commit()
        headers = box.headers(dev, "developer")
        for role in ("owner", "developer"):
            response = box.client.put(f"/api/v1/developer/users/{target}/roles", headers=headers, json={"role": role, "action": "grant"})
            ensure(response.status_code == 403, f"developer granted {role} ({response.status_code})")
        own = box.client.put(f"/api/v1/developer/users/{dev}/roles", headers=headers, json={"role": "sales_executive", "action": "grant"})
        ensure(own.status_code == 409, f"developer changed its own roles ({own.status_code})")
        _status(box.client.put(f"/api/v1/developer/users/{target}/roles", headers=headers, json={"role": "sales_executive", "action": "grant"}), 200, "grant sales_executive")
        seller = box.user("guard-seller@example.com", ["sales_executive"])
        denied = box.client.get("/api/v1/developer/roles", headers=box.headers(seller, "sales_executive"))
        ensure(denied.status_code == 403, f"sales executive reached the developer API ({denied.status_code})")
    return "developer cannot grant owner/developer or change own roles; can grant built-in staff roles; non-developers refused"


@probe("owner_digest")
def p_owner_digest(ctx: Context) -> str:
    kernel = ctx.kernel()
    from app.workers.automation_tasks import ProductionAutomationWorker

    digest = ProductionAutomationWorker(kernel).generate_daily_owner_digest()
    ensure(isinstance(digest, dict) and digest, "owner digest is empty")
    numeric = {k: v for k, v in digest.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
    ensure(all(v >= 0 for v in numeric.values()), f"negative digest figures: {numeric}")
    with ctx.sandbox() as box:
        staff = box.user("digest-staff@example.com", ["finance_manager"])
        owner = box.user("digest-owner@example.com", ["owner"])
        denied = box.client.post("/api/v1/automation/run-cycle", headers=box.headers(staff, "finance_manager"))
        ensure(denied.status_code == 403, f"non-owner triggered the automation cycle ({denied.status_code})")
        _status(box.client.post("/api/v1/automation/run-cycle", headers=box.headers(owner, "owner")), 200, "owner automation cycle")
    return f"digest fields {sorted(digest)}; only the owner can trigger the cycle"


# ── developer division ────────────────────────────────────────────────────────────────────
@probe("durable_ledger_numbering")
def p_durable_ledger_numbering(ctx: Context) -> str:
    """GST document numbers are sequential per financial year and fit Rule 46; tax splits reconcile to the paisa."""
    ctx.backend()
    from decimal import Decimal

    from app.core.config import settings
    from app.services import ledger_service as ledger

    with ctx.sandbox() as box:
        with box.Session() as session:
            invoices = [ledger.allocate_document_number(session, "INV")[0] for _ in range(3)]
            credit = ledger.allocate_document_number(session, "CRN")[0]
            session.commit()
    _label, fy_short = ledger.financial_year(ledger.today_ist())
    prefix = settings.GST_DOCUMENT_PREFIX
    ensure(invoices == [f"{prefix}/{fy_short}/INV{i:05d}" for i in (1, 2, 3)], f"invoice numbers not sequential: {invoices}")
    ensure(credit == f"{prefix}/{fy_short}/CRN00001", f"credit notes must have their own series: {credit}")
    ensure(all(len(number) <= 16 for number in invoices + [credit]), "GST Rule 46 allows at most 16 characters")
    ensure(ledger.financial_year(dt.date(2027, 3, 31))[0] == "2026-27" and ledger.financial_year(dt.date(2027, 4, 1))[0] == "2027-28",
           "financial year must roll over on 1 April")
    rng = random.Random(46)
    for _ in range(500):
        gross = Decimal(rng.randint(100, 50_000_000)) / 100
        for state in ("27", "29"):
            split = ledger.split_inclusive_amount(gross, 0.18, state)
            ensure(split["taxable"] + split["cgst"] + split["sgst"] + split["igst"] == gross, f"{gross} does not reconcile: {split}")
            ensure((split["igst"] == 0) == (state == settings.COMPANY_STATE_CODE), f"wrong supply type for state {state}: {split}")
    return f"{invoices[0]}…{invoices[-1]}, {credit}; ≤16 chars; FY rolls on 1 April; 1,000 tax-inclusive splits reconcile exactly"


@probe("razorpay_webhook_guard")
def p_razorpay_webhook_guard(ctx: Context) -> str:
    """The public webhook rejects bad signatures and missing event ids, and applies each event id once."""
    ctx.backend()
    from app.core.config import settings
    from app.services import razorpay_gateway as gateway

    previous = settings.RAZORPAY_WEBHOOK_SECRET
    settings.RAZORPAY_WEBHOOK_SECRET = secrets.token_urlsafe(24)
    url = "/api/v1/payments/razorpay/webhook"
    try:
        with ctx.sandbox() as box:
            body = json.dumps({"event": "payment.captured", "payload": {"payment": {"entity": {
                "id": "pay_probe0001", "order_id": "order_probe_unknown", "amount": 100}}}}).encode()
            signed = {"X-Razorpay-Signature": gateway.webhook_signature(body), "Content-Type": "application/json"}
            forged = box.client.post(url, content=body, headers={**signed, "X-Razorpay-Signature": "0" * 64, "X-Razorpay-Event-Id": "evt_probe"})
            ensure(forged.status_code == 400, f"forged signature returned {forged.status_code}")
            tampered = box.client.post(url, content=body + b" ", headers={**signed, "X-Razorpay-Event-Id": "evt_probe"})
            ensure(tampered.status_code == 400, "a body that differs by one byte must not verify")
            missing_id = box.client.post(url, content=body, headers=signed)
            ensure(missing_id.status_code == 400, f"missing X-Razorpay-Event-Id returned {missing_id.status_code}")
            first = box.client.post(url, content=body, headers={**signed, "X-Razorpay-Event-Id": "evt_probe"})
            ensure(first.status_code == 200 and _json(first).get("status") == "ignored", f"first delivery: {first.status_code} {_json(first)}")
            replay = box.client.post(url, content=body, headers={**signed, "X-Razorpay-Event-Id": "evt_probe"})
            ensure(_json(replay).get("status") == "duplicate", f"replayed event was not de-duplicated: {_json(replay)}")
    finally:
        settings.RAZORPAY_WEBHOOK_SECRET = previous
    return "forged/tampered signature → 400, missing event id → 400, first delivery recorded, replay → duplicate"


@probe("account_lockout")
def p_account_lockout(ctx: Context) -> str:
    ctx.backend()
    from app.core.config import settings

    with ctx.sandbox() as box:
        box.user("lockout-probe@example.com", ["customer"])
        attempt = {"email": "lockout-probe@example.com", "portal": "customer"}
        for _ in range(settings.LOGIN_MAX_FAILED_ATTEMPTS):
            wrong = box.client.post("/api/v1/auth/login", json={**attempt, "password": "wrong-password-1"})
            ensure(wrong.status_code == 401, f"wrong password returned {wrong.status_code}")
        locked = box.client.post("/api/v1/auth/login", json={**attempt, "password": "SandboxPassw0rd!2026"})
        ensure(locked.status_code == 429 and locked.headers.get("Retry-After"), f"account not locked: {locked.status_code}")
    return f"{settings.LOGIN_MAX_FAILED_ATTEMPTS} failures lock password sign-in for {settings.LOGIN_LOCKOUT_MINUTES} min (429 + Retry-After), even with the right password"


@probe("live_listing_resolution")
def p_live_listing_resolution(ctx: Context) -> str:
    """Regression guard: pricing, requests and holds must resolve database listings, not only seed fixtures."""
    with ctx.sandbox() as box:
        vendor = box.user("live-vendor@example.com", ["vendor"], vendor_status="Approved")
        customer = box.user("live-customer@example.com", ["customer"])
        box.live_asset(vendor, code="VND-PROBE-0001")
        headers = box.headers(customer, "customer")
        estimate = box.client.post("/api/v1/pricing/estimate", headers=headers, json={"items": [{"asset_id": "VND-PROBE-0001"}]})
        ensure(estimate.status_code == 200, f"estimate for a live listing failed: {estimate.status_code} {_json(estimate)}")
        start = dt.date.today() + dt.timedelta(days=30)
        order = box.client.post("/api/v1/campaign-orders", headers=headers, json={
            "items": [{"asset_id": "VND-PROBE-0001"}], "start_date": start.isoformat(),
            "end_date": (start + dt.timedelta(days=30)).isoformat(), "idempotency_key": "probe-live-listing-01"})
        ensure(order.status_code == 201, f"campaign request for a live listing failed: {order.status_code} {_json(order)}")
        hold = box.client.post("/api/v1/bookings/holds", headers=headers, json={
            "asset_id": "VND-PROBE-0001", "start_date": start.isoformat(), "end_date": (start + dt.timedelta(days=30)).isoformat()})
        ensure(hold.status_code == 201, f"hold on a live listing failed: {hold.status_code} {_json(hold)}")
        clash = box.client.post("/api/v1/bookings/holds", headers=headers, json={
            "asset_id": "VND-PROBE-0001", "start_date": start.isoformat(), "end_date": (start + dt.timedelta(days=30)).isoformat()})
        ensure(clash.status_code == 409, f"overlapping hold was not refused: {clash.status_code}")
    return "a database-only listing prices, accepts a campaign request and a hold; an overlapping hold is refused"


@probe("route_table_integrity")
def p_route_table_integrity(ctx: Context) -> str:
    backend = ctx.backend()
    pairs = [(m, r.path) for r in backend.routes for m in r.methods - {"HEAD", "OPTIONS"}]
    duplicates = sorted({f"{m} {p}" for m, p in pairs if pairs.count((m, p)) > 1})
    ensure(not duplicates, f"duplicate route registrations: {duplicates}")
    schema = backend.app.openapi()
    operation_ids = [op.get("operationId") for item in schema["paths"].values() for op in item.values() if isinstance(op, dict)]
    ensure(all(operation_ids), "an OpenAPI operation has no operationId")
    ensure(len(operation_ids) == len(set(operation_ids)), "duplicate OpenAPI operationIds")
    return f"{len(operation_ids)} OpenAPI operations, unique paths and operation IDs"


def _describe_access(route, backend: Backend) -> str:
    from app.core.dependencies import get_current_active_user

    notes: List[str] = []

    def walk(dependant) -> None:
        for dep in dependant.dependencies:
            call = dep.call
            cells = {}
            if getattr(call, "__closure__", None):
                cells = dict(zip(call.__code__.co_freevars, (c.cell_contents for c in call.__closure__)))
            if getattr(call, "__name__", "") == "permission_guard":
                notes.append(f"permission `{cells.get('permission')}`")
            elif getattr(call, "__name__", "") == "scope_guard":
                scopes = "/".join(sorted(cells.get("allowed", [])))
                notes.append(f"scope {scopes}" + (" (approved vendors)" if "VENDOR" in scopes and cells.get("require_approved_vendor", True) else ""))
            elif getattr(call, "__name__", "") == "role_guard":
                notes.append("role " + "/".join(sorted(cells.get("allowed", []))))
            elif call is get_current_active_user and not notes:
                notes.append("authenticated session")
            walk(dep)

    walk(route.dependant)
    if not notes:
        return "public"
    unique = list(dict.fromkeys(n for n in notes if n != "authenticated session")) or ["authenticated session"]
    return "; ".join(unique)


def render_openapi_reference(backend: Backend) -> str:
    groups: Dict[str, List[Tuple[str, str, str, str]]] = {}
    for route in backend.routes:
        if not route.include_in_schema:
            continue
        module = route.endpoint.__module__.rsplit(".", 1)[-1]
        group = {"routes": "platform", "auth": "auth"}.get(module, module)
        summary = (route.endpoint.__doc__ or "").strip().splitlines()[0] if route.endpoint.__doc__ else route.endpoint.__name__.replace("_", " ")
        for method in sorted(route.methods - {"HEAD", "OPTIONS"}):
            groups.setdefault(group, []).append((route.path, method, _describe_access(route, backend), summary.replace("|", "\\|")))
    total = sum(len(rows) for rows in groups.values())
    lines = [
        "# DreamsAdverstings REST API reference",
        "",
        "<!-- Generated by `python scripts/run_45_agents.py --agent D01 --repair` from the live FastAPI route table. Do not edit by hand. -->",
        "",
        f"**{total} OpenAPI operations.** Every path is served under the API origin; browsers reach them through the same-origin",
        "Next.js proxy `/api/backend/<path without /api/v1>` (session cookie attached server-side) and authentication through",
        "`/api/auth/<action>`. Access shows the server-side guard: `public`, an authenticated session, a portal scope",
        "(`CUSTOMER`, `VENDOR`, `STAFF`, `ADMIN`), a role, or a permission from `backend/app/core/security.py`. The non-schema",
        "`GET /metrics` Prometheus endpoint is restricted to internal networks by Nginx.",
        "",
    ]
    for group in sorted(groups, key=lambda g: (g != "platform", g != "auth", g)):
        lines += [f"## {group.replace('_', ' ').title()}", "", "| Method | Path | Access | Handler |", "|---|---|---|---|"]
        for path, method, access, summary in sorted(groups[group]):
            lines.append(f"| `{method}` | `{path}` | {access} | {summary} |")
        lines.append("")
    return "\n".join(lines)


@probe("openapi_reference_sync")
def p_openapi_reference_sync(ctx: Context) -> str:
    backend = ctx.backend()
    expected = render_openapi_reference(backend)
    current = read(OPENAPI_REFERENCE) if OPENAPI_REFERENCE.exists() else ""
    if current != expected:
        if ctx.args.repair:
            OPENAPI_REFERENCE.write_text(expected, encoding="utf-8")
            ctx.repairs.append(f"regenerated {rel(OPENAPI_REFERENCE)} from the live route table")
        else:
            raise CheckFailed(f"{rel(OPENAPI_REFERENCE)} is out of date with the route table; run `python scripts/run_45_agents.py --agent D01 --repair`")
    total = len([1 for r in backend.routes if r.include_in_schema for m in r.methods - {"HEAD", "OPTIONS"}])
    flow = read(ROOT / "docs" / "architecture" / "ENDPOINT_FLOW_ARCHITECTURE.md")
    stated = re.search(r"\*\*(\d+) OpenAPI operations\*\*", flow)
    ensure(stated and int(stated.group(1)) == total, f"ENDPOINT_FLOW_ARCHITECTURE.md states {stated.group(1) if stated else 'no'} operations; the app has {total}")
    return f"{rel(OPENAPI_REFERENCE)} and ENDPOINT_FLOW_ARCHITECTURE.md agree with the {total}-operation route table"


@probe("developer_control_plane_contract")
def p_developer_control_plane_contract(ctx: Context) -> str:
    backend = ctx.backend()
    dashboard = FRONTEND / "components" / "portal" / "developer-dashboard.tsx"
    sites = [s for s in ctx.call_sites() if s.file == dashboard and s.kind == "backend"]
    ensure(len(sites) >= 10, f"only {len(sites)} developer API calls found in the dashboard")
    broken = [f"{rel(s.file)}:{s.line} {s.method} {s.path}" for s in sites if not backend.resolve(s.method, s.path)]
    ensure(not broken, "developer dashboard calls unregistered routes: " + "; ".join(broken))
    doc = read(ROOT / "docs" / "architecture" / "DEVELOPER_CONTROL_PLANE.md")
    missing = []
    for methods, path in re.findall(r"^\|\s*([A-Z/]+)\s*\|\s*`([^`]+)`", doc, re.M):
        base = path.split("?")[0]
        variants = [base.replace("[/{id}]", ""), base.replace("[/{id}]", "/{id}")] if "[/{id}]" in base else [base]
        for method in methods.split("/"):
            # "GET/PATCH /issues[/{id}]" documents GET on the list and PATCH on one item:
            # each method must resolve on at least one of the documented variants.
            concrete = [re.sub(r"\{[^}]+\}", PARAM, v[len("/api/v1/"):]) for v in variants if v.startswith("/api/v1/")]
            if not any(backend.resolve(method, c) for c in concrete):
                missing.append(f"{method} {base}")
    ensure(not missing, f"DEVELOPER_CONTROL_PLANE.md documents unregistered endpoints: {missing}")
    compile(read(ROOT / "scripts" / "grant_developer_role.py"), "grant_developer_role.py", "exec")
    return f"{len(sites)} dashboard calls and every documented control-plane endpoint resolve; grant script compiles"


@probe("bff_contract")
def p_bff_contract(ctx: Context) -> str:
    backend = ctx.backend()
    actions = ctx.auth_actions()
    for action, path in actions.items():
        ensure(backend.has("POST", "/api/v1" + path), f"BFF auth action {action} → {path} is not a POST route")
    auth_route = read(FRONTEND / "app" / "api" / "auth" / "[action]" / "route.ts")
    ensure("/auth/logout" in auth_route and backend.has("POST", "/api/v1/auth/logout"), "logout is not forwarded to POST /auth/logout")
    cookie_sets = re.findall(r"cookies\.set\([^;]*?\{([^}]*)\}", auth_route, re.S)
    ensure(cookie_sets and all("httpOnly: true" in c and 'sameSite: "strict"' in c for c in cookie_sets), "an auth cookie is not HttpOnly + SameSite=Strict")
    ensure("isSameOriginRequest(request)" in auth_route, "auth route no longer enforces same-origin requests")
    proxy = read(FRONTEND / "app" / "api" / "backend" / "[...path]" / "route.ts")
    exported = set(re.findall(r"export const (GET|POST|PUT|PATCH|DELETE) = proxy", proxy))
    ensure(exported == {"GET", "POST", "PUT", "PATCH", "DELETE"}, f"proxy exports only {sorted(exported)}")
    ensure('headers.set("authorization", `Bearer ${accessToken}`)' in proxy, "proxy does not attach the session cookie as a Bearer token")
    ensure('part === ".."' in proxy, "proxy no longer rejects path traversal segments")
    middleware = read(FRONTEND / "middleware.ts")
    matcher = re.search(r"matcher:\s*\[(.*?)\]", middleware, re.S)
    ensure(matcher, "middleware matcher missing")
    missing = [prefix for prefix in PORTAL_PREFIXES if f'"{prefix}/:path*"' not in matcher.group(1)]
    ensure(not missing, f"middleware does not protect {missing}")
    ensure('header.alg !== "HS256"' in middleware and 'claims.type !== "access"' in middleware, "middleware token checks weakened")
    return f"{len(actions)} auth actions + logout map to POST routes; HttpOnly/Strict cookies; proxy exports 5 methods; middleware guards all 5 portals"


@probe("frontend_call_sweep")
def p_frontend_call_sweep(ctx: Context) -> str:
    sites = ctx.call_sites()
    broken = [f"{rel(s.file)}:{s.line} {s.method} {s.path}" for s in sites if not ctx.resolve_site(s)]
    ensure(not broken, "frontend calls without a matching route: " + "; ".join(broken))
    files = len({s.file for s in sites})
    return f"{len(sites)} API call sites in {files} files resolve to live routes with the right method"


def app_routes() -> List[str]:
    routes = []
    for page in (FRONTEND / "app").rglob("page.tsx"):
        parts = [p for p in page.parent.relative_to(FRONTEND / "app").parts if not (p.startswith("(") and p.endswith(")"))]
        routes.append("/" + "/".join(parts))
    return sorted(routes)


@probe("internal_links")
def p_internal_links(ctx: Context) -> str:
    routes = app_routes()
    public = {"/" + str(p.relative_to(FRONTEND / "public")) for p in (FRONTEND / "public").rglob("*") if p.is_file()}
    pattern = re.compile(r"""(?:href=\{?|router\.(?:push|replace)\(|location\.(?:assign|replace)\(|new URL\()\s*(['"`])(/[^'"`]*)\1""")
    checked, broken = 0, []
    for path in frontend_source_files():
        source = read(path)
        for match in pattern.finditer(source):
            target = re.sub(r"\$\{[^}]*\}", PARAM, match.group(2)).split("?")[0].split("#")[0] or "/"
            if target.startswith("/api/") or target in public:
                continue
            checked += 1
            if not any(path_matches(re.sub(r"\[[^\]]+\]", "{x}", route), target if target != "/" else "/") or route == target for route in routes):
                broken.append(f"{rel(path)}:{source.count(chr(10), 0, match.start()) + 1} → {target}")
    ensure(not broken, "links to routes that do not exist: " + "; ".join(broken))
    return f"{checked} internal links/navigations resolve across {len(routes)} app routes"


@probe("legacy_prototype_redirects")
def p_legacy_prototype_redirects(ctx: Context) -> str:
    config = read(FRONTEND / "next.config.mjs")
    prototypes = sorted(p.name for p in (FRONTEND / "public").glob("*.html"))
    routes = app_routes()
    missing, bad_targets = [], []
    for name in prototypes:
        hit = re.search(rf"\['/{re.escape(name)}',\s*'([^']+)'\]", config)
        if not hit:
            missing.append(name)
        elif hit.group(1) not in routes:
            bad_targets.append(f"{name} → {hit.group(1)}")
    ensure(not missing, f"legacy prototypes still served without a redirect: {missing}")
    ensure(not bad_targets, f"legacy redirects point to missing routes: {bad_targets}")
    ensure("async redirects()" in config, "next.config.mjs does not register redirects()")
    return f"{len(prototypes)} archived public/*.html prototypes redirect to live routes"


@probe("api_client_route_sync")
def p_api_client_route_sync(ctx: Context) -> str:
    client = FRONTEND / "lib" / "api-client.ts"
    sites = [s for s in ctx.call_sites() if s.file == client]
    broken = [f"api-client.ts:{s.line} {s.method} {s.path}" for s in sites if not ctx.resolve_site(s)]
    ensure(len(sites) >= 25, f"only {len(sites)} client calls recognised; scanner may be out of date")
    ensure(not broken, "api-client.ts calls routes that do not exist: " + "; ".join(broken))
    return f"{len(sites)} api-client calls resolve (method + path)"


@probe("inventory_type_contract")
def p_inventory_type_contract(ctx: Context) -> str:
    with ctx.sandbox() as box:
        data = _status(box.client.get("/api/v1/inventory", params={"limit": 3}), 200, "inventory")
    ensure(data["items"], "inventory is empty")
    note = _contract(data["items"][0], FRONTEND / "types" / "marketplace.ts", "MediaAsset", "GET /inventory item")
    estimate_source = read(FRONTEND / "lib" / "api-client.ts")
    ensure("'estimate' in payload" in estimate_source, "calculatePricing no longer validates the estimate envelope")
    return note


@probe("typescript_typecheck")
def p_typescript_typecheck(ctx: Context) -> Check:
    return ctx.tsc()


@probe("migration_chain")
def p_migration_chain(ctx: Context) -> str:
    revisions: Dict[str, Optional[str]] = {}
    for path in sorted((BACKEND / "migrations" / "versions").glob("*.py")):
        text = read(path)
        rev = re.search(r'^revision\s*=\s*["\']([^"\']+)', text, re.M)
        down = re.search(r'^down_revision\s*=\s*(None|["\']([^"\']+)["\'])', text, re.M)
        ensure(rev and down, f"{path.name}: revision identifiers missing")
        revisions[rev.group(1)] = down.group(2)
    bases = [r for r, d in revisions.items() if d is None]
    ensure(len(bases) == 1, f"expected one base revision, found {bases}")
    children: Dict[str, List[str]] = {}
    for rev, down in revisions.items():
        if down:
            ensure(down in revisions, f"{rev} points at unknown down_revision {down}")
            children.setdefault(down, []).append(rev)
    branches = {k: v for k, v in children.items() if len(v) > 1}
    ensure(not branches, f"migration branches: {branches}")
    chain, cursor = [], bases[0]
    while cursor:
        chain.append(cursor)
        cursor = (children.get(cursor) or [None])[0]
    ensure(len(chain) == len(revisions), "revisions not reachable from the base")
    numbering = [int(re.match(r"(\d{3})_", rev).group(1)) if re.match(r"\d{3}_", rev) else None for rev in chain]
    ensure(numbering == list(range(1, len(chain) + 1)),
           f"revisions must be numbered 001…{len(chain):03d} in chain order without gaps; chain is {chain}")
    return f"linear chain of {len(chain)}: {chain[0]} → {chain[-1]}"


@probe("migration_model_parity")
def p_migration_model_parity(ctx: Context) -> str:
    ctx.backend()
    from alembic import command
    from alembic.autogenerate import compare_metadata
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from sqlalchemy import create_engine
    from sqlalchemy.pool import StaticPool

    from app.models.entities import Base

    # In-memory SQLite shared through StaticPool: every connection sees the same database, and
    # nothing is written to disk. (A file database fails with "disk I/O error" on FUSE/network
    # mounts such as a synced or bridged project folder, where SQLite locking is unreliable.)
    url = "sqlite://"
    engine = create_engine(url, poolclass=StaticPool, connect_args={"check_same_thread": False})
    previous = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    root_logger = logging.getLogger()
    saved = (root_logger.level, list(root_logger.handlers))
    try:
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            with engine.begin() as connection:
                config.attributes["connection"] = connection
                command.upgrade(config, "head")
        import warnings

        from sqlalchemy import inspect as sa_inspect

        with warnings.catch_warnings(record=True) as caught, engine.connect() as connection:
            warnings.simplefilter("always")
            diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
            head = connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar()
            inspector = sa_inspect(connection)
            duplicate_fks = []
            for table in inspector.get_table_names():
                seen_fks = [(tuple(fk["constrained_columns"]), fk["referred_table"], tuple(fk["referred_columns"]))
                            for fk in inspector.get_foreign_keys(table)]
                duplicate_fks += [f"{table}.{','.join(k[0])}→{k[1]}" for k in set(seen_fks) if seen_fks.count(k) > 1]
        schema_warnings = [str(w.message) for w in caught if "sqlalchemy" in (w.category.__module__ or "")]
    finally:
        engine.dispose()
        os.environ["DATABASE_URL"] = previous or "sqlite://"
        root_logger.setLevel(saved[0])
        root_logger.handlers[:] = saved[1]
    ensure(not diff, f"models and migrations differ after upgrade head: {diff[:5]}")
    ensure(not duplicate_fks, f"fresh `alembic upgrade head` creates duplicate foreign keys: {sorted(duplicate_fks)}")
    ensure(not schema_warnings, f"SQLAlchemy warnings while reflecting the migrated schema: {schema_warnings[:3]}")
    return f"upgrade head → {head}; no model/migration differences, no duplicate foreign keys, no reflection warnings"


@probe("seed_idempotency")
def p_seed_idempotency(ctx: Context) -> str:
    from sqlalchemy import func, select

    from app import seed
    from app.models.entities import Permission, Role, RolePermission

    with ctx.sandbox() as box:
        original = seed.SessionLocal
        seed.SessionLocal = box.Session
        counts = []
        try:
            for _ in range(2):
                with contextlib.redirect_stdout(io.StringIO()):
                    seed.run_seed()
                with box.Session() as session:
                    counts.append(tuple(session.scalar(select(func.count(model.id))) for model in (Role, Permission, RolePermission)))
        finally:
            seed.SessionLocal = original
    ensure(counts[0] == counts[1], f"second seed run changed row counts {counts[0]} → {counts[1]}")
    ensure(counts[0][0] > 0 and counts[0][2] > 0, "seed created no roles or role permissions")
    return f"RBAC seed idempotent: roles/permissions/bindings {counts[0]} after one and two runs"


@probe("orphan_guard")
def p_orphan_guard(ctx: Context) -> str:
    """Orphan hygiene: the schema rejects dangling references and seeding plus the cleanup cycle leave none."""
    from sqlalchemy import BigInteger, Integer
    from sqlalchemy.exc import IntegrityError

    ctx.backend()
    from app import seed
    from app.models.entities import Base, UserRole
    from app.workers import worker

    unguarded = [f"{table.name}.{column.name}" for table in Base.metadata.sorted_tables for column in table.columns
                 if column.name.endswith("_id") and not column.primary_key
                 and isinstance(column.type, (Integer, BigInteger)) and not column.foreign_keys]
    ensure(not unguarded, f"integer *_id columns without a foreign key can hold orphan references: {unguarded[:8]}")
    guarded = sum(1 for table in Base.metadata.sorted_tables for column in table.columns if column.foreign_keys)

    with ctx.sandbox() as box:
        with box.engine.connect() as connection:  # StaticPool: one connection, so the pragma sticks for the sandbox
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        original_seed, original_worker = seed.SessionLocal, worker.SessionLocal
        seed.SessionLocal = worker.SessionLocal = box.Session
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                seed.run_seed()
            box.user("orphan-check@example.com", ["customer"])
            worker.expire_auth_artifacts()
            worker.release_expired_booking_holds()
        finally:
            seed.SessionLocal, worker.SessionLocal = original_seed, original_worker
        rejected = False
        with box.Session() as session:
            session.add(UserRole(user_id=987654321, role_id=987654321))
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
                rejected = True
        with box.engine.connect() as connection:
            violations = connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
    ensure(rejected, "database accepted a user_roles row pointing at a missing user and role (foreign keys not enforced)")
    ensure(not violations, f"orphan rows after seed + cleanup cycle: {violations[:5]}")
    return (f"{guarded} foreign-key columns, no unguarded *_id columns; orphan insert rejected; "
            "foreign_key_check clean after RBAC seed, auth-artifact expiry and stale-hold release")


@probe("repo_hygiene")
def p_repo_hygiene(ctx: Context) -> str:
    caches = [p for p in ROOT.rglob("__pycache__") if "node_modules" not in p.parts and ".git" not in p.parts]
    if caches and ctx.args.repair:
        for cache in caches:
            shutil.rmtree(cache, ignore_errors=True)
        ctx.repairs.append(f"removed {len(caches)} __pycache__ directories")
        caches = [p for p in caches if p.exists()]
    ensure(not caches, f"{len(caches)} __pycache__ directories on disk (run with --repair): {[rel(p) for p in caches[:5]]}")
    if not (ROOT / ".git").exists() or not shutil.which("git"):
        raise CheckWarning("not a git checkout or git unavailable; tracked-artifact check skipped")
    proc = run_command(["git", "ls-files"], ROOT, timeout=60)
    ensure(proc.returncode == 0, f"git ls-files failed: {proc.stderr.strip()}")
    bad_patterns = [r"(^|/)__pycache__/", r"\.py[cod]$", r"\.(db|sqlite3)$", r"\.tsbuildinfo$", r"(^|/)test-results/", r"(^|/)\.env$", r"(^|/)node_modules/", r"(^|/)\.next/"]
    tracked = [line for line in proc.stdout.splitlines() if any(re.search(p, line) for p in bad_patterns)]
    ensure(not tracked, f"build artifacts or secrets tracked by git (git rm --cached them): {tracked[:8]}")
    ignore = read(ROOT / ".gitignore")
    for needed in (".env", "__pycache__/", "*.db", "*.tsbuildinfo", ".agent-runtime/"):
        ensure(needed in ignore, f".gitignore lacks {needed}")
    return "no __pycache__ on disk; no caches, local databases, build info, test results or .env tracked; .gitignore covers them"


@probe("shell_syntax")
def p_shell_syntax(ctx: Context, scripts: Optional[List[Path]] = None) -> str:
    bash = shutil.which("bash")
    if not bash:
        raise CheckWarning("bash not available; shell syntax not checked")
    targets = scripts or sorted((ROOT / "scripts").glob("*.sh"))
    for script in targets:
        proc = run_command([bash, "-n", str(script)], ROOT, timeout=30)
        ensure(proc.returncode == 0, f"{rel(script)}: {proc.stderr.strip()}")
        ensure(read(script).startswith("#!"), f"{rel(script)} has no shebang")
    return "bash -n passes: " + ", ".join(rel(s) for s in targets)


@probe("seed_data_integrity")
def p_seed_data_integrity(ctx: Context) -> str:
    records = json.loads(read(BACKEND / "app" / "seed_data.json"))
    required = {"id", "city", "area", "title", "format_code", "width_ft", "height_ft", "display_cost_pm", "lat", "lng", "status", "is_demo_data"}
    incomplete = [row.get("id", "?") for row in records if not required <= set(row)]
    ensure(not incomplete, f"seed rows missing required fields: {incomplete[:6]}")
    ensure(all(row["is_demo_data"] is True for row in records), "seed rows must stay labelled is_demo_data=true")
    return f"{len(records)} seed rows complete and labelled as demo data"


@probe("worker_db_jobs")
def p_worker_db_jobs(ctx: Context) -> str:
    from sqlalchemy import select

    from app.models.entities import OTPVerification, UserSession
    from app.workers import worker

    with ctx.sandbox() as box:
        uid = box.user("worker-user@example.com", ["customer"])
        now = dt.datetime.utcnow()
        with box.Session() as session:
            session.add_all([
                UserSession(session_id="sess-old", user_id=uid, portal_scope="CUSTOMER", expires_at=now - dt.timedelta(minutes=1)),
                UserSession(session_id="sess-live", user_id=uid, portal_scope="CUSTOMER", expires_at=now + dt.timedelta(hours=1)),
                OTPVerification(user_id=uid, destination_hash="h", purpose="login", code_hash="c", expires_at=now - dt.timedelta(minutes=1), attempts=0),
            ])
            session.commit()
        original = worker.SessionLocal
        worker.SessionLocal = box.Session
        try:
            result = worker.expire_auth_artifacts(now=now)
            released = worker.release_expired_booking_holds(now=now)
        finally:
            worker.SessionLocal = original
        with box.Session() as session:
            revoked = {row.session_id: row.revoked_at is not None for row in session.scalars(select(UserSession))}
    ensure(revoked == {"sess-old": True, "sess-live": False}, f"session expiry wrong: {revoked}")
    ensure(result["otp_challenges_expired"] >= 1, f"expired OTP not consumed: {result}")
    ensure(released == 0, "worker released holds on an empty booking table")
    return f"expire_auth_artifacts → {result}; release_expired_booking_holds runs against the current schema"


@probe("compose_worker_entrypoint")
def p_compose_worker_entrypoint(ctx: Context) -> str:
    ctx.backend()
    import importlib

    module = importlib.import_module("app.workers.worker")
    ensure(callable(getattr(module, "main", None)), "app.workers.worker has no main()")
    for compose in ("docker-compose.yml", "docker-compose.prod.yml"):
        text = read(ROOT / compose)
        ensure('command: ["python", "-m", "app.workers.worker"]' in text, f"{compose} worker does not run python -m app.workers.worker")
    return "worker module imports with main(); both compose files start it"


def _load_yaml(path: Path) -> Any:
    try:
        import yaml  # PyYAML ships with uvicorn[standard]
    except ImportError as exc:
        raise CheckWarning(f"PyYAML unavailable ({exc}); YAML structure not parsed") from exc
    return yaml.safe_load(read(path))


@probe("compose_nginx_consistency")
def p_compose_nginx_consistency(ctx: Context) -> str:
    ctx.backend()
    import importlib

    dev = _load_yaml(ROOT / "docker-compose.yml")
    prod = _load_yaml(ROOT / "docker-compose.prod.yml")
    for name, doc, required in (("docker-compose.yml", dev, {"postgres", "redis", "migrate", "backend", "worker", "frontend"}),
                                ("docker-compose.prod.yml", prod, {"postgres", "redis", "migrate", "backend", "worker", "frontend", "nginx"})):
        services = set(doc.get("services", {}))
        ensure(required <= services, f"{name} lacks services {sorted(required - services)}")
        backend_cmd = doc["services"]["backend"].get("command", [])
        ensure("app.api.routes:app" in backend_cmd, f"{name} backend command {backend_cmd} does not serve app.api.routes:app")
        ensure(doc["services"]["migrate"].get("command") == ["alembic", "upgrade", "head"], f"{name} migrate job does not run alembic upgrade head")
        for svc in ("backend", "frontend"):
            build = doc["services"][svc].get("build", {})
            dockerfile = (ROOT / build.get("context", ".") / build.get("dockerfile", "Dockerfile")).resolve()
            ensure(dockerfile.exists(), f"{name} {svc} Dockerfile {dockerfile} missing")
    module, attr = "app.api.routes:app".split(":")
    ensure(hasattr(importlib.import_module(module), attr), "uvicorn target app.api.routes:app does not import")
    nginx = read(ROOT / "infrastructure" / "docker" / "nginx.conf")
    upstreams = dict(re.findall(r"upstream (\w+) \{\s*server ([\w.-]+:\d+)", nginx))
    ensure(upstreams.get("frontend_upstream") == "frontend:3000" and upstreams.get("backend_upstream") == "backend:8000", f"nginx upstreams {upstreams}")
    ensure("frontend" in prod["services"] and "backend" in prod["services"], "nginx upstream services missing in prod compose")
    for location in ("/api/auth/", "/api/backend/", "/api/v1/auth/"):
        ensure(f"location ^~ {location}" in nginx, f"nginx has no location for {location}")
    return f"compose services and commands consistent; nginx upstreams {upstreams}; auth/proxy locations present"


@probe("dockerfile_hardening")
def p_dockerfile_hardening(ctx: Context) -> str:
    notes = []
    for name in ("Dockerfile.backend", "Dockerfile.frontend"):
        text = read(ROOT / "infrastructure" / "docker" / name)
        users = re.findall(r"^USER\s+(\S+)", text, re.M)
        ensure(users and users[-1] not in ("root", "0"), f"{name} final stage runs as root")
        ensure(re.search(r"^HEALTHCHECK\s", text, re.M), f"{name} has no HEALTHCHECK")
        notes.append(f"{name}: USER {users[-1]}, HEALTHCHECK")
    return "; ".join(notes)


@probe("standalone_script_syntax")
def p_standalone_script_syntax(ctx: Context) -> str:
    node = shutil.which("node")
    if not node:
        raise CheckWarning("node not available; copy-standalone-assets.mjs not syntax-checked")
    script = FRONTEND / "scripts" / "copy-standalone-assets.mjs"
    proc = run_command([node, "--check", str(script)], FRONTEND, timeout=60)
    ensure(proc.returncode == 0, proc.stderr.strip())
    ensure("next build" in read(FRONTEND / "package.json") and "copy-standalone-assets.mjs" in read(FRONTEND / "package.json"), "build script no longer copies standalone assets")
    return "node --check passes; npm run build copies standalone assets"


@probe("jwt_integrity")
def p_jwt_integrity(ctx: Context) -> str:
    ctx.backend()
    import base64

    from app.core.security import create_jwt_token, decode_jwt_token
    from app.models.entities import UserSession
    from sqlalchemy import select

    def b64(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

    def b64d(part: str) -> bytes:
        return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))

    access = create_jwt_token("42", "customer", "access")
    claims = decode_jwt_token(access, "access")
    ensure(claims["sub"] == "42" and claims["portal_scope"] == "CUSTOMER" and claims.get("jti"), f"unexpected claims {claims}")
    header, payload, signature = access.split(".")
    elevated = json.loads(b64d(payload))
    elevated.update(role="owner", portal_scope="ADMIN")
    forged = {
        "privilege-escalated payload": f"{header}.{b64(json.dumps(elevated).encode())}.{signature}",
        "alg=none header": f"{b64(json.dumps({'alg': 'none', 'typ': 'JWT'}).encode())}.{payload}.",
        "refresh token used as access": create_jwt_token("42", "customer", "refresh"),
        "expired token": create_jwt_token("42", "customer", "access", expires_delta=dt.timedelta(seconds=-5)),
        "garbage": "not.a.jwt",
    }
    for label, token in forged.items():
        try:
            decode_jwt_token(token, "access")
        except PermissionError:
            continue
        raise CheckFailed(f"{label} was accepted")
    with ctx.sandbox() as box:
        customer = box.user("jwt-customer@example.com", ["customer"])
        headers = box.headers(customer, "customer")
        _status(box.client.get("/api/v1/customer/profile", headers=headers), 200, "live session")
        with box.Session() as session:
            for row in session.scalars(select(UserSession).where(UserSession.user_id == customer)):
                row.revoked_at = dt.datetime.utcnow()
            session.commit()
        revoked = box.client.get("/api/v1/customer/profile", headers=headers)
        ensure(revoked.status_code == 401, f"token of a revoked session still works ({revoked.status_code})")
    return "valid token decodes; forged payload, alg=none, refresh-as-access, expired and garbage tokens rejected; revoked session → 401"


@probe("role_scope_matrix")
def p_role_scope_matrix(ctx: Context) -> str:
    ctx.backend()
    from app.core.security import ROLE_PERMISSIONS, ROLE_PORTAL_SCOPE, STAFF_ROLES

    unscoped = sorted(set(ROLE_PERMISSIONS) - set(ROLE_PORTAL_SCOPE))
    ensure(not unscoped, f"roles without a portal scope: {unscoped}")
    expected = {"customer": "CUSTOMER", "vendor": "VENDOR", "owner": "ADMIN", "developer": "STAFF"}
    for role, scope in expected.items():
        ensure(ROLE_PORTAL_SCOPE[role] == scope, f"{role} maps to {ROLE_PORTAL_SCOPE[role]}, expected {scope}")
    ensure(all(ROLE_PORTAL_SCOPE[r] == "STAFF" for r in STAFF_ROLES if r != "owner"), "a staff role maps outside STAFF")
    owner_leaks = sorted(f"{role}:{perm}" for role, perms in ROLE_PERMISSIONS.items() if role != "owner" for perm in perms if perm.startswith("owner:"))
    ensure(not owner_leaks, f"owner-only permissions held by other roles: {owner_leaks}")
    ensure(all(p.startswith("developer:") for p in ROLE_PERMISSIONS["developer"]), "developer role holds non-developer permissions")
    ensure(not any(p.startswith(("manage:", "owner:")) for p in ROLE_PERMISSIONS["customer"] + ROLE_PERMISSIONS["vendor"]), "customer/vendor hold staff permissions")
    middleware = read(FRONTEND / "middleware.ts")
    for token in ('claims.portal_scope !== "CUSTOMER"', 'claims.portal_scope !== "VENDOR"', 'claims.kyc_status !== "APPROVED"',
                  'claims.portal_scope === "ADMIN" || claims.portal_scope === "STAFF"', 'claims.role !== "developer" && claims.role !== "owner"'):
        ensure(token in middleware, f"middleware no longer checks: {token}")
    return f"{len(ROLE_PERMISSIONS)} roles scoped; customer/vendor/owner/staff/developer separated; owner:* only on owner; middleware gates match"


@probe("auth_form_flows")
def p_auth_form_flows(ctx: Context) -> str:
    form = read(FRONTEND / "app" / "auth" / "_components" / "AuthForm.tsx")
    actions = set(re.findall(r'action = "([a-z-]+)"', form)) | set(re.findall(r'fetch\("/api/auth/([a-z-]+)"', form))
    known = set(ctx.auth_actions())
    ensure(actions and actions <= known, f"AuthForm uses BFF actions {sorted(actions - known)} that /api/auth/[action] does not map")
    ensure(form.count("purpose=password_reset") >= 2, "a forgot-password entry point drops purpose=password_reset")
    ensure('name="new_password"' in form, "verify-otp page cannot collect a new password")
    with ctx.sandbox() as box:
        email, old, new = "reset-customer@example.com", "OldPassword#2026", "NewPassword#2027"
        box.user(email, ["customer"], password=old)
        requested = _status(box.client.post("/api/v1/auth/otp/request", json={"email": email, "portal": "customer", "purpose": "password_reset"}), 202, "reset code request")
        code = requested.get("debug_code")
        ensure(code, "password-reset OTP was not echoed in local mode")
        weak = box.client.post("/api/v1/auth/otp/verify", json={"email": email, "code": code, "purpose": "password_reset", "new_password": "short"})
        ensure(weak.status_code == 422, f"short new password accepted ({weak.status_code})")
        done = _status(box.client.post("/api/v1/auth/otp/verify", json={"email": email, "code": code, "purpose": "password_reset", "new_password": new}), 200, "reset")
        ensure(done.get("password_reset") is True, f"reset response {done}")
        _status(box.client.post("/api/v1/auth/login", json={"portal": "customer", "email": email, "password": new}), 200, "login with new password")
        _status(box.client.post("/api/v1/auth/login", json={"portal": "customer", "email": email, "password": old}), 401, "login with old password")
        unknown = _status(box.client.post("/api/v1/auth/otp/request", json={"email": "nobody@example.com", "portal": "customer", "purpose": "password_reset"}), 202, "unknown account")
        ensure("debug_code" not in unknown, "OTP request reveals whether an account exists")
    return f"AuthForm actions {sorted(actions)} map to the BFF; reset purpose kept on both entry points; OTP reset end-to-end; unknown emails not enumerated"


@probe("pytest_full_suite")
def p_pytest_full_suite(ctx: Context) -> str:
    files = sorted(p.name for p in (BACKEND / "tests").glob("test_*.py"))
    expected = {"test_auth_otp.py", "test_pricing_accuracy.py", "test_api_endpoint_checkpoints.py", "test_dashboard_accuracy.py", "test_production_upgrade.py", "test_marketplace.py"}
    ensure(expected <= set(files), f"missing suites: {sorted(expected - set(files))}")
    result = ctx.pytest_results()
    ensure(result["returncode"] == 0, "pytest failed:\n" + tail(result["output"], 25))
    failed = sorted(k for k, v in result["cases"].items() if v == "failed")
    ensure(not failed, f"failing tests: {failed}")
    warnings = result["counts"].get("warnings", 0) + result["counts"].get("warning", 0)
    ensure(warnings == 0, f"pytest reported {warnings} warning(s): {result['summary']}")
    per_file: Dict[str, int] = {}
    for key in result["cases"]:
        per_file[key.split("::")[0].split("/")[-1]] = per_file.get(key.split("::")[0].split("/")[-1], 0) + 1
    return f"{result['summary']} — " + ", ".join(f"{k} {v}" for k, v in sorted(per_file.items()))


@probe("ci_runs_full_suite")
def p_ci_runs_full_suite(ctx: Context) -> str:
    workflow = _load_yaml(ROOT / ".github" / "workflows" / "ci-cd.yml")
    steps = workflow["jobs"]["backend"]["steps"]
    runs = [str(step.get("run", "")) for step in steps]
    ensure(any(re.search(r"pytest\b.*backend/tests\s*$", r.strip()) for r in runs), f"CI backend job does not run the full test directory: {runs}")
    ensure(any(re.search(r"ruff==\d", r) for r in runs), "CI installs an unpinned ruff (new releases change the default rule set)")
    ensure((BACKEND / "ruff.toml").exists() and "select" in read(BACKEND / "ruff.toml"), "backend/ruff.toml with an explicit rule selection is missing")
    ruff = shutil.which("ruff") or next((str(c) for c in (Path(sys.executable).parent / "ruff",) if c.exists()), None)
    if ruff:
        proc = run_command([ruff, "check", "backend/app", "backend/tests", "--no-cache"], ROOT, timeout=120)
        ensure(proc.returncode == 0, "ruff check fails:\n" + tail(proc.stdout, 15))
        return "CI runs `pytest backend/tests` with pinned ruff; local ruff check passes"
    return "CI runs `pytest backend/tests` with pinned ruff and an explicit rule set (ruff not installed locally)"


E2E_JWT_SECRET = "local-e2e-secret"  # the frontend webServer default in frontend/playwright.config.ts
SYSTEM_CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium", "/usr/bin/chromium-browser",
]


def _browser_launches(node: str, executable: Optional[str] = None) -> bool:
    """True when Playwright can actually start Chromium (bundled revision, or ``executable``) on this host."""
    options = json.dumps({"executablePath": executable} if executable else {})
    script = ("require('@playwright/test').chromium.launch(" + options + ")"
              ".then(b => b.close()).then(() => process.exit(0), () => process.exit(1));")
    try:
        return run_command([node, "-e", script], FRONTEND, timeout=90).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _http_ok(url: str, timeout: float = 2.0) -> bool:
    import urllib.request

    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310 - local health probe only
            return response.status == 200
    except OSError:
        return False


@contextlib.contextmanager
def e2e_backend():
    """Serve the real FastAPI app where the BFF expects it (``BACKEND_INTERNAL_URL``, default 127.0.0.1:8013).

    Reuses a backend that is already answering ``/ready``. Otherwise migrates and RBAC-seeds a scratch SQLite database
    in ``.agent-runtime/``, starts uvicorn with this interpreter, and stops it and removes the scratch files afterwards.
    """
    url = os.environ.get("BACKEND_INTERNAL_URL", "http://127.0.0.1:8013/api/v1").rstrip("/")
    if _http_ok(url + "/ready"):
        yield url, f"reused the backend already serving {url}"
        return
    match = re.fullmatch(r"https?://(?:127\.0\.0\.1|localhost):(\d+)/api/v1", url)
    ensure(match, f"BACKEND_INTERNAL_URL={url} is not answering /ready and is not a local address the orchestrator can start")
    RUNTIME.mkdir(exist_ok=True)
    database, log_path = RUNTIME / "e2e-backend.sqlite3", RUNTIME / "e2e-backend.log"
    discard(database)
    env = {"APP_ENV": "development", "DATABASE_URL": f"sqlite:///{database}", "DEV_OTP_ECHO": "true", "DEV_OTP_BYPASS_CODE": "",
           "JWT_SECRET_KEY": os.environ.get("JWT_SECRET_KEY", E2E_JWT_SECRET), "AWS_S3_BUCKET_NAME": ""}
    process = None
    try:
        for step in ([sys.executable, "-m", "alembic", "upgrade", "head"], [sys.executable, "-m", "app.seed"]):
            proc = run_command(step, BACKEND, timeout=300, env=env)
            ensure(proc.returncode == 0, f"E2E backend setup `{' '.join(step[2:])}` failed:\n" + tail(proc.stdout + proc.stderr))
        merged = {**_ORIGINAL_ENV, "PYTHONDONTWRITEBYTECODE": "1", **env}
        with open(log_path, "w", encoding="utf-8") as log:
            process = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.api.routes:app", "--host", "127.0.0.1",
                                        "--port", match.group(1), "--log-level", "warning"],
                                       cwd=str(BACKEND), env=merged, stdout=log, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline and process.poll() is None and not _http_ok(url + "/ready", timeout=1.0):
            time.sleep(0.5)
        if not _http_ok(url + "/ready"):
            raise CheckFailed("E2E backend did not become ready on " + url + ":\n" + tail(log_path.read_text(encoding="utf-8")))
        yield url, f"started FastAPI on {url} against a migrated, RBAC-seeded scratch database"
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
        discard(database)
        discard(log_path)


def run_browser_suite() -> str:
    """Run every Playwright spec in a real browser against a production build and the live FastAPI backend."""
    node, cli = shutil.which("node"), FRONTEND / "node_modules" / "@playwright" / "test" / "cli.js"
    ensure(node and cli.exists(), "Playwright is not installed (cd frontend && npm ci)")
    env = {"JWT_SECRET_KEY": os.environ.get("JWT_SECRET_KEY", E2E_JWT_SECRET)}
    if os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH"):
        browser = os.environ["PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH"]
    elif _browser_launches(node):
        browser = "Playwright Chromium"
    else:
        system = next((c for c in SYSTEM_CHROME_CANDIDATES if Path(c).exists() and _browser_launches(node, c)), None)
        if system is None:
            raise CheckWarning("no launchable browser for the E2E run: `cd frontend && npx playwright install chromium`, "
                               "or set PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH to a Chrome/Chromium binary")
        env["PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH"] = browser = system
    with e2e_backend() as (url, backend_note):
        env["BACKEND_INTERNAL_URL"] = url
        proc = run_command([node, str(cli), "test", "--reporter=line"], FRONTEND, timeout=1800, env=env)
    output = proc.stdout + proc.stderr
    ensure(proc.returncode == 0, "Playwright E2E failed:\n" + tail(output, 30))
    passed = re.search(r"(\d+) passed", output)
    return f"browser run: {passed.group(1) if passed else 'all'} tests passed in {browser}; {backend_note}"


@probe("playwright_inventory")
def p_playwright_inventory(ctx: Context) -> Any:
    specs = sorted(p.name for p in (FRONTEND / "e2e").glob("*.spec.ts"))
    ensure(specs == ["auth-origin.spec.ts", "marketplace.spec.ts", "portals.spec.ts"], f"spec files: {specs}")
    routes = app_routes()
    targets, mocked = [], []
    for spec in (FRONTEND / "e2e").glob("*.spec.ts"):
        text = read(spec)
        targets += [(spec.name, t.split("?")[0]) for t in re.findall(r"page\.goto\(['\"`]([^'\"`]+)['\"`]", text)]
        mocked += [(spec.name, m) for m in re.findall(r"page\.route\(['\"`]\*\*/api/backend/([^'\"`*]+)", text)]
        mocked += [(spec.name, m) for m in re.findall(r"path\s*===\s*['\"`]([^'\"`]+)['\"`]", text)]
    bad = [f"{s} → {t}" for s, t in targets if not any(path_matches(re.sub(r"\[[^\]]+\]", "{x}", r), t) or r == t for r in routes)]
    ensure(not bad, f"specs navigate to missing routes: {bad}")
    backend = ctx.backend()
    stale = [f"{s} mocks {m}" for s, m in mocked if not backend.resolve_any_method(m.split("?")[0])]
    ensure(not stale, f"specs mock backend paths that no longer exist: {stale}")
    node, cli = shutil.which("node"), FRONTEND / "node_modules" / "@playwright" / "test" / "cli.js"
    if not node or not cli.exists():
        raise CheckWarning("Playwright not installed (cd frontend && npm ci); specs not listed")
    proc = run_command([node, str(cli), "test", "--list"], FRONTEND, timeout=180)
    total = re.search(r"Total: (\d+) tests? in (\d+) files?", proc.stdout)
    ensure(proc.returncode == 0 and total, "playwright test --list failed:\n" + tail(proc.stdout + proc.stderr))
    summary = f"{total.group(1)} tests in {total.group(2)} specs listed; {len(targets)} navigations and {len(mocked)} mocked API paths match live routes"
    if not ctx.args.e2e:
        return Check("playwright_browser_run", INFO, summary + ". Browser run NOT executed in this invocation (add --e2e: it starts "
                     "the backend itself and uses Playwright Chromium or a local Chrome)")
    return summary + "; " + run_browser_suite()


def _terraform_blocks(text: str) -> List[Tuple[str, Tuple[str, ...], str]]:
    blocks = []
    header = re.compile(r'^\s*(resource|data|variable|output|provider|module|terraform|locals)\b((?:\s+"[^"]*")*)\s*\{', re.M)
    for match in header.finditer(text):
        if text[:match.start()].count("{") - text[:match.start()].count("}") != 0:
            continue
        labels = tuple(re.findall(r'"([^"]*)"', match.group(2)))
        open_index = match.end() - 1
        try:
            body, _ = _balanced(text, open_index)
        except ValueError:
            body = ""
        blocks.append((match.group(1), labels, body))
    return blocks


@probe("terraform_static")
def p_terraform_static(ctx: Context) -> Any:
    folder = ROOT / "infrastructure" / "terraform"
    seen: Dict[Tuple[str, Tuple[str, ...]], str] = {}
    duplicates, terraform_blocks, providers, names = [], 0, [], {}
    declared_resources, declared_data, variables = set(), set(), set()
    references, var_refs = set(), set()
    for path in sorted(folder.glob("*.tf")):
        text = read(path)
        ensure(text.count("{") == text.count("}"), f"{path.name}: unbalanced braces")
        for kind, labels, body in _terraform_blocks(text):
            if kind == "terraform":
                terraform_blocks += "required_providers" in body
                continue
            if kind == "provider":
                if "alias" not in body:
                    providers.append(f"{path.name}:{labels}")
                continue
            key = (kind, labels)
            if key in seen and kind not in ("locals",):
                duplicates.append(f"{kind} {'.'.join(labels)} in {seen[key]} and {path.name}")
            seen[key] = path.name
            if kind == "resource":
                declared_resources.add(".".join(labels))
                literal = re.search(r'^\s*name\s*=\s*"([^"]+)"', body, re.M)
                if literal and labels[0] in ("aws_ecr_repository", "aws_ecs_cluster"):
                    names.setdefault((labels[0], literal.group(1)), []).append(path.name)
            elif kind == "data":
                declared_data.add(".".join(labels))
            elif kind == "variable":
                variables.add(labels[0])
        references |= set(re.findall(r"(?<![\w.\"])(aws_[a-z0-9_]+\.[a-z0-9_]+)", text))
        var_refs |= set(re.findall(r"\bvar\.([a-z0-9_]+)", text))
        references |= {f"data:{r}" for r in re.findall(r"\bdata\.(aws_[a-z0-9_]+\.[a-z0-9_]+)", text)}
    ensure(not duplicates, f"duplicate Terraform declarations: {duplicates}")
    ensure(terraform_blocks == 1, f"{terraform_blocks} required_providers blocks (exactly one allowed)")
    ensure(len(providers) == 1, f"{len(providers)} default aws provider blocks: {providers}")
    clashes = {f"{k[0]} name {k[1]}": v for k, v in names.items() if len(v) > 1}
    ensure(not clashes, f"resources with clashing physical names: {clashes}")
    unresolved = sorted(r for r in references if not r.startswith("data:") and r not in declared_resources)
    unresolved += sorted(r for r in references if r.startswith("data:") and r[5:] not in declared_data)
    ensure(not unresolved, f"references to undeclared resources/data: {unresolved}")
    missing_vars = sorted(var_refs - variables)
    ensure(not missing_vars, f"undeclared variables referenced: {missing_vars}")
    summary = f"{len(declared_resources)} resources, {len(variables)} variables, one provider and terraform block, all references resolve"
    terraform = shutil.which("terraform")
    if not terraform:
        return Check("terraform_validate", INFO, summary + "; `terraform validate` not run (terraform CLI not installed)")
    with_dir = ["-chdir=" + str(folder)]
    init = run_command([terraform, *with_dir, "init", "-backend=false", "-input=false", "-no-color"], ROOT, timeout=600)
    if init.returncode != 0:
        raise CheckWarning(summary + "; terraform init -backend=false failed (provider download?): " + tail(init.stderr, 5))
    validate = run_command([terraform, *with_dir, "validate", "-no-color"], ROOT, timeout=300)
    ensure(validate.returncode == 0, "terraform validate failed:\n" + tail(validate.stdout + validate.stderr, 15))
    return summary + "; terraform validate passes"


@probe("ci_workflow_lint")
def p_ci_workflow_lint(ctx: Context) -> str:
    workflow = _load_yaml(ROOT / ".github" / "workflows" / "ci-cd.yml")
    jobs = workflow.get("jobs", {})
    ensure({"backend", "frontend"} <= set(jobs), f"workflow jobs: {sorted(jobs)}")
    frontend_runs = " ".join(str(step.get("run", "")) for step in jobs["frontend"]["steps"])
    for needed in ("npm ci", "npm run lint", "npm run build", "test:e2e"):
        ensure(needed in frontend_runs, f"frontend job does not run `{needed}`")
    deploy = jobs.get("deploy-ecs", {})
    ensure("ENABLE_AWS_ECS_DEPLOY" in str(deploy.get("if", "")), "ECS deploy is not gated by ENABLE_AWS_ECS_DEPLOY")
    ensure(workflow.get("permissions", {}).get("contents") == "read", "workflow default token permissions are not read-only")
    return f"jobs {sorted(jobs)}; frontend gates lint/build/e2e; ECS deploy opt-in; read-only default token"


# ═════════════════════════════════════ generic checks ═══════════════════════════════════
def check_definition(agent: Agent, all_ids: set) -> Check:
    problems = [f"missing {key}" for key in REQUIRED_KEYS if not agent.meta.get(key) and key not in ("api_endpoints",)]
    if "api_endpoints" not in agent.meta:
        problems.append("missing api_endpoints")
    prefix = DIVISION_PREFIX.get(agent.division)
    if agent.path.parent.name != agent.division:
        problems.append(f"division {agent.division!r} but file is in {agent.path.parent.name}/")
    if not prefix or not re.fullmatch(rf"{prefix}\d\d", agent.id):
        problems.append(f"id {agent.id!r} does not match division {agent.division}")
    if agent.path.name[:3].upper() != agent.id:
        problems.append(f"file name {agent.path.name} does not start with {agent.id.lower()}")
    if agent.name != agent.path.stem:
        problems.append(f"name {agent.name!r} should equal the file slug {agent.path.stem!r} (Claude Code subagent identifier)")
    expected_command = f"python scripts/run_45_agents.py --agent {agent.id}"
    if agent.verification_command != expected_command:
        problems.append(f"verification_command should be `{expected_command}`")
    unknown_probes = [p for p in agent.probes if p not in PROBES]
    if unknown_probes:
        problems.append(f"unknown probes {unknown_probes}")
    unknown_deps = [d for d in agent.depends_on if d not in all_ids]
    if unknown_deps:
        problems.append(f"unknown depends_on {unknown_deps}")
    if not agent.probes and not agent.tests:
        problems.append("no probes or tests: the agent would verify nothing beyond file presence")
    return Check("definition", FAIL if problems else PASS, "; ".join(problems) or "frontmatter complete and consistent")


def check_owned_files(agent: Agent) -> Tuple[Check, List[Path]]:
    found, missing = [], []
    for pattern in agent.owned_files:
        matches = expand_owned(pattern)
        (found.extend(matches) if matches else missing.append(pattern))
    if missing:
        return Check("owned_files", FAIL, "missing: " + ", ".join(missing)), found
    return Check("owned_files", PASS, f"{len(found)} files present"), found


def check_python(files: List[Path]) -> Optional[Check]:
    python_files = [p for p in files if p.suffix == ".py"]
    if not python_files:
        return None
    for path in python_files:
        try:
            compile(read(path), str(path), "exec")
        except SyntaxError as exc:
            return Check("python_compile", FAIL, f"{rel(path)}:{exc.lineno}: {exc.msg}")
    return Check("python_compile", PASS, f"{len(python_files)} Python files compile")


def check_endpoints(agent: Agent, ctx: Context) -> Optional[Check]:
    if not agent.api_endpoints:
        return None
    backend = ctx.backend()
    missing = []
    for spec in agent.api_endpoints:
        parts = spec.split(None, 1)
        if len(parts) != 2 or not backend.has(parts[0].upper(), parts[1]):
            missing.append(spec)
    if missing:
        return Check("api_endpoints", FAIL, "not registered: " + "; ".join(missing))
    return Check("api_endpoints", PASS, f"{len(agent.api_endpoints)} endpoints registered")


def check_models(agent: Agent, ctx: Context) -> Optional[Check]:
    if not agent.models:
        return None
    ctx.backend()
    from app.models import entities

    missing = [name for name in agent.models if not hasattr(getattr(entities, name, None), "__table__")]
    if missing:
        return Check("models", FAIL, "missing SQLAlchemy models: " + ", ".join(missing))
    tables = [getattr(entities, name).__table__.name for name in agent.models]
    return Check("models", PASS, "mapped: " + ", ".join(tables))


def check_frontend_calls(agent: Agent, files: List[Path], ctx: Context) -> Optional[Check]:
    owned = {p.resolve() for p in files if p.suffix in (".ts", ".tsx")}
    if not owned:
        return None
    scanned = {s.file.resolve() for s in ctx.call_sites()}
    sites = [s for s in ctx.call_sites() if s.file.resolve() in owned]
    sites += [site for path in sorted(owned - scanned) for site in scan_call_sites(path)]  # owned files outside the swept folders
    if not sites:
        return Check("frontend_calls", PASS, "owned UI files make no direct API calls")
    broken = [f"{rel(s.file)}:{s.line} {s.method} {s.path}" for s in sites if not ctx.resolve_site(s)]
    if broken:
        return Check("frontend_calls", FAIL, "unresolved: " + "; ".join(broken))
    return Check("frontend_calls", PASS, f"{len(sites)} API calls resolve to live routes")


def case_state(cases: Dict[str, str], test: str) -> Optional[str]:
    """State of a pytest case; a parametrized test passes only if every variant passes."""
    if test in cases:
        return cases[test]
    variants = [state for key, state in cases.items() if key.startswith(test + "[")]
    if not variants:
        return None
    return "failed" if "failed" in variants else "skipped" if all(v == "skipped" for v in variants) else "passed"


def check_tests(agent: Agent, ctx: Context) -> Optional[Check]:
    if not agent.tests:
        return None
    results = ctx.pytest_results(None if ctx.args.full_pytest else agent.tests)
    missing = [t for t in agent.tests if case_state(results["cases"], t) is None]
    failed = [t for t in agent.tests if case_state(results["cases"], t) == "failed"]
    if missing:
        return Check("tests", FAIL, "tests not found (renamed or deleted?): " + ", ".join(missing))
    if failed:
        return Check("tests", FAIL, "failing: " + ", ".join(failed))
    return Check("tests", PASS, f"{len(agent.tests)} pytest cases pass")


def run_probe(name: str, ctx: Context) -> Check:
    func = PROBES[name]
    try:
        outcome = func(ctx)
    except CheckFailed as exc:
        return Check(name, FAIL, str(exc))
    except CheckWarning as exc:
        return Check(name, WARN, str(exc))
    except Exception as exc:  # noqa: BLE001 - any crash is a failed probe, with location
        frame = traceback.extract_tb(exc.__traceback__)[-1]
        return Check(name, FAIL, f"{exc.__class__.__name__}: {exc} ({Path(frame.filename).name}:{frame.lineno})")
    if isinstance(outcome, Check):
        return Check(name, outcome.status, outcome.detail)
    return Check(name, PASS, str(outcome))


def run_agent(agent: Agent, ctx: Context, all_ids: set) -> AgentResult:
    started = time.perf_counter()
    result = AgentResult(agent)
    result.checks.append(check_definition(agent, all_ids))
    owned, files = check_owned_files(agent)
    result.checks.append(owned)
    for builder in (lambda: check_python(files), lambda: check_endpoints(agent, ctx), lambda: check_models(agent, ctx),
                    lambda: check_frontend_calls(agent, files, ctx), lambda: check_tests(agent, ctx)):
        try:
            check = builder()
        except CheckFailed as exc:
            check = Check("backend", FAIL, str(exc))
        if check:
            result.checks.append(check)
    for name in agent.probes:
        if name in PROBES:
            result.checks.append(run_probe(name, ctx))
    result.seconds = time.perf_counter() - started
    return result


# ═════════════════════════════════════ reporting ═══════════════════════════════════════
def git_changed_files() -> List[str]:
    if not shutil.which("git") or not (ROOT / ".git").exists():
        return []
    proc = run_command(["git", "status", "--porcelain", "--untracked-files=all"], ROOT, timeout=60)
    rows, caches, definitions = [], 0, 0
    for line in proc.stdout.splitlines():
        state, path = line[:2], line[3:].strip().strip('"')
        if path.startswith(".agent-runtime") or path.endswith(".code-workspace"):
            continue
        if "__pycache__/" in path:
            caches += 1
            continue
        if path.startswith(("agents/", ".claude/agents/")) and state.strip() in ("??", "A"):
            definitions += 1
            continue
        label = {"M": "modified", "A": "added", "D": "untracked from git (file kept on disk)", "?": "new", "R": "renamed"}.get(state.strip()[:1] or "M", state)
        rows.append(f"`{path}` — {label}")
    if definitions:
        rows.insert(0, f"`{rel(agents_dir())}/` — {definitions} new agent definition files")
    if caches:
        rows.append(f"`backend/app/**/__pycache__/*.pyc` — {caches} compiled files untracked from git and removed from disk")
    return rows


def render_report(results: List[AgentResult], ctx: Context, scope: str, seconds: float) -> str:
    now = dt.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
    healthy = sum(r.status == HEALTHY for r in results)
    pytest_line = ctx._pytest["summary"] if ctx._pytest else "not run in this invocation"
    tsc_line = ctx._tsc.detail if ctx._tsc else "not run in this invocation"
    lines = [
        "# 45-Agent Status Report",
        "",
        f"Generated {now} by `python scripts/run_45_agents.py {scope}` in {seconds:.0f}s from `{rel(agents_dir())}/`.",
        "",
        f"**{healthy}/{len(results)} agents HEALTHY / ACTIVE.** Backend pytest: {pytest_line}. TypeScript: {tsc_line}.",
        "",
        "Execution order (Developer → Vendor → Staff → Owner, each agent after its `depends_on`): "
        + " → ".join(r.agent.id for r in results) + ".",
        "",
        "HEALTHY / ACTIVE means every check an agent owns passed against the current code: its files exist and compile, its",
        "endpoints are registered, its frontend calls resolve, its pytest cases pass and its probes (which execute real code",
        "against an isolated in-memory database) hold. It does not mean the go-live gates in",
        "`docs/audits/PRODUCTION_ARCHITECTURE_AUDIT.md` are met; each agent's open boundaries are listed below.",
        "",
    ]
    for division in ("vendor", "staff", "owner", "developer"):
        group = sorted((r for r in results if r.agent.division == division), key=lambda r: r.agent.id)
        if not group:
            continue
        ok = sum(r.status == HEALTHY for r in group)
        lines += [f"## {division.title()} division ({ok}/{len(group)} healthy)", "",
                  "| Agent | Status | Checks | Evidence |", "|---|---|---|---|"]
        for res in group:
            passed = sum(c.status in (PASS, INFO) for c in res.checks)
            evidence = "; ".join(f"**{c.name}**: {c.detail}" for c in res.checks if c.name not in ("definition", "owned_files", "python_compile", "models"))
            evidence = evidence.replace("|", "\\|").replace("\n", " ")
            lines.append(f"| **{res.agent.id}** {res.agent.title} | {res.status} | {passed}/{len(res.checks)} | {evidence} |")
        lines.append("")
    problems = [(r.agent.id, c) for r in results for c in r.checks if c.status in (FAIL, WARN)]
    lines += ["## Open findings", ""]
    lines += [f"- **{agent_id} · {c.name}** ({c.status}): {c.detail}" for agent_id, c in problems] or ["- None. Every selected agent passed all of its checks."]
    info = [(r.agent.id, c) for r in results for c in r.checks if c.status == INFO]
    if info:
        lines += ["", "## Not executed in this environment", ""]
        lines += [f"- **{agent_id} · {c.name}**: {c.detail}" for agent_id, c in info]
    lines += ["", "## Known boundaries (not defects; tracked go-live work)", ""]
    for res in results:
        boundary = _boundaries(res.agent)
        if boundary:
            lines.append(f"- **{res.agent.id}**: " + " ".join(boundary))
    if ctx.repairs:
        lines += ["", "## Repairs applied by this run", ""] + [f"- {item}" for item in ctx.repairs]
    changed = git_changed_files()
    if changed:
        lines += ["", "## Working-tree changes (uncommitted)", ""] + [f"- {row}" for row in changed]
    lines += ["", "## Commands", "", "```bash",
              "python scripts/run_45_agents.py --all                    # everything, writes this report",
              "python scripts/run_45_agents.py --division vendor        # vendor | staff | owner | developer",
              "python scripts/run_45_agents.py --agent S03              # one agent",
              "python scripts/run_45_agents.py --agent D01 --repair     # regenerate docs/api/OPENAPI_REFERENCE.md",
              "python scripts/run_45_agents.py --all --e2e              # also run Playwright in a real browser",
              "cd backend && pytest -q                                  # backend suites only",
              "docker compose up --build                                # full local stack (Compose v1: docker-compose up --build)",
              "```", ""]
    return "\n".join(lines)


def _boundaries(agent: Agent) -> List[str]:
    text = read(agent.path)
    section = re.search(r"^## Boundaries\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    if not section:
        return []
    return [line.strip()[2:] for line in section.group(1).splitlines() if line.strip().startswith("- ")]


def print_result(result: AgentResult, verbose: bool) -> None:
    colour = {HEALTHY: "\033[32m", DEGRADED: "\033[33m", FAILED: "\033[31m"}[result.status] if sys.stdout.isatty() else ""
    reset = "\033[0m" if colour else ""
    print(f"{colour}{result.status:<17}{reset} {result.agent.id} {result.agent.title} ({result.seconds:.1f}s)")
    for check in result.checks:
        if verbose or check.status in (FAIL, WARN, INFO):
            print(f"    {check.status:<4} {check.name}: {check.detail}")


# ═════════════════════════════════════ entry point ══════════════════════════════════════
def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run the DreamsAdverstings 45-agent verification workforce.")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--all", action="store_true", help="run all 45 agents (Developer → Vendor → Staff → Owner) and write the status report")
    target.add_argument("--division", choices=DIVISION_ORDER, help="run every agent in one division")
    target.add_argument("--agent", help="run one agent, e.g. V01, S03, O02, D09")
    target.add_argument("--list", action="store_true", help="list agents and exit")
    parser.add_argument("--repair", action="store_true", help="apply safe mechanical repairs (regenerate the API reference, remove __pycache__)")
    parser.add_argument("--e2e", action="store_true", help="also run the Playwright browser suite: starts the backend on :8013 if needed, uses Playwright Chromium or a local Chrome")
    parser.add_argument("--report", type=Path, default=None, help=f"report path (default {rel(REPORT_PATH)} for --all)")
    parser.add_argument("--verbose", "-v", action="store_true", help="print every check, not only problems")
    args = parser.parse_args(argv)

    agents, errors = load_agents()
    for error in errors:
        print(f"definition error: {error}", file=sys.stderr)
    agents, order_errors = dependency_order(agents)
    errors = list(errors) + order_errors
    for error in order_errors:
        print(f"definition error: {error}", file=sys.stderr)
    by_id = {a.id: a for a in agents}
    counts = {d: sum(a.division == d for a in agents) for d in DIVISION_ORDER}

    if args.list:
        for agent in agents:
            print(f"{agent.id}  {agent.division:<9} {agent.title}")
        print(f"\n{len(agents)} agents: " + ", ".join(f"{d} {counts[d]}" for d in DIVISION_ORDER))
        return 0 if not errors else 1

    if args.agent:
        selected = [by_id.get(args.agent.upper())]
        if selected[0] is None:
            print(f"Unknown agent {args.agent}. Use --list.", file=sys.stderr)
            return 2
    elif args.division:
        selected = [a for a in agents if a.division == args.division]
    else:
        selected = agents
    args.full_pytest = bool(args.all or args.division)

    ctx = Context(args)
    started = time.perf_counter()
    print(f"DreamsAdverstings agent workforce · {len(selected)} agent(s) · definitions in {rel(agents_dir())}/")
    if agents_dir() != AGENT_DIR_CANDIDATES[0]:
        print("  note: .claude/agents/ not found; using the legacy agents/ folder")
    if args.all:
        wrong = {d: (counts[d], EXPECTED_COUNTS[d]) for d in DIVISION_ORDER if counts[d] != EXPECTED_COUNTS[d]}
        if wrong or errors:
            print(f"Roster problem: {wrong or ''} {errors or ''}", file=sys.stderr)
    results = []
    all_ids = set(by_id)
    for agent in selected:
        result = run_agent(agent, ctx, all_ids)
        results.append(result)
        print_result(result, args.verbose)
    elapsed = time.perf_counter() - started
    healthy = sum(r.status == HEALTHY for r in results)
    print(f"\n{healthy}/{len(results)} HEALTHY / ACTIVE in {elapsed:.0f}s" + (f" · repairs: {'; '.join(ctx.repairs)}" if ctx.repairs else ""))

    report_path = args.report or (REPORT_PATH if args.all else None)
    if report_path:
        scope = "--all" if args.all else f"--division {args.division}" if args.division else f"--agent {args.agent}"
        scope += " --repair" if args.repair else ""
        scope += " --e2e" if args.e2e else ""
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(render_report(results, ctx, scope, elapsed), encoding="utf-8")
        print(f"Report written to {rel(report_path)}")
    if RUNTIME.exists() and not any(RUNTIME.iterdir()):
        with contextlib.suppress(OSError):
            RUNTIME.rmdir()
    roster_ok = not errors and (not args.all or all(counts[d] == EXPECTED_COUNTS[d] for d in DIVISION_ORDER))
    return 0 if healthy == len(results) and roster_ok else 1


if __name__ == "__main__":
    sys.exit(main())
