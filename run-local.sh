#!/usr/bin/env bash
# DreamsAdverstings: run the whole app on this machine with one command (macOS or Linux).
#
#   ./run-local.sh            build the frontend once, then serve it (fast pages)
#   ./run-local.sh --dev      Next.js dev server with hot reload instead
#   ./run-local.sh --reset    start again with an empty local database and fresh demo accounts
#
# Starts the FastAPI backend on 127.0.0.1:8013, the website on http://localhost:3000 and a local
# background worker. Everything local lives in .local-dev/ (git-ignored): the SQLite database, a
# Python virtualenv, generated secrets, the demo sign-ins and the logs. Press Ctrl+C to stop.
# Needs Python 3.11 or 3.12 and Node.js 18.18+ (20 LTS recommended). No Docker, Postgres or Redis.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STATE="$ROOT/.local-dev"
BACKEND_PORT="${BACKEND_PORT:-8013}"
FRONTEND_PORT="${FRONTEND_PORT:-3000}"
MODE="prod"
RESET=0

usage() { sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; }
say() { printf '\033[1;32m>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!\033[0m %s\n' "$*" >&2; }
die() { printf '\033[1;31mx\033[0m %s\n' "$*" >&2; exit 1; }

for arg in ${1+"$@"}; do
  case "$arg" in
    --dev) MODE="dev" ;;
    --reset) RESET=1 ;;
    -h|--help) usage; exit 0 ;;
    *) usage; die "Unknown option: $arg" ;;
  esac
done
mkdir -p "$STATE"
chmod 700 "$STATE"

# --- toolchain -------------------------------------------------------------------------------------
# Python 3.11/3.12: the pinned pydantic-core and psycopg2 wheels do not exist for 3.13 yet.
PY_BOOT=""
for candidate in python3.12 python3.11 python3; do
  if command -v "$candidate" >/dev/null 2>&1 &&
     "$candidate" -c 'import sys; sys.exit(not ((3, 11) <= sys.version_info[:2] <= (3, 12)))' 2>/dev/null; then
    PY_BOOT="$(command -v "$candidate")"
    break
  fi
done
[ -n "$PY_BOOT" ] || die "Python 3.11 or 3.12 is required (found: $(python3 --version 2>&1 || echo none)). macOS: brew install python@3.12"

if ! command -v node >/dev/null 2>&1; then
  NVM_SH="${NVM_DIR:-$HOME/.nvm}/nvm.sh"
  if [ -s "$NVM_SH" ]; then
    set +eu
    . "$NVM_SH" >/dev/null 2>&1
    nvm use default >/dev/null 2>&1 || nvm use node >/dev/null 2>&1
    set -eu
  fi
fi
command -v node >/dev/null 2>&1 || die "Node.js is required: install Node 20 LTS from https://nodejs.org (or: nvm install 20)."
node -e 'const [a, b] = process.versions.node.split(".").map(Number); process.exit(a > 18 || (a === 18 && b >= 18) ? 0 : 1)' ||
  die "Node.js $(node -v) is too old for Next.js 15; install Node 20 LTS (nvm install 20)."
command -v npm >/dev/null 2>&1 || die "npm is missing; reinstall Node.js."

sha_of() {  # sha_of FILE... -> one hash over the listed files (missing files are skipped)
  "$PY_BOOT" - "$@" <<'PY'
import hashlib, os, sys
digest = hashlib.sha256()
for path in sys.argv[1:]:
    if os.path.isfile(path):
        digest.update(path.encode() + b"\0" + open(path, "rb").read())
print(digest.hexdigest())
PY
}

port_busy() {
  "$PY_BOOT" - "$1" <<'PY'
import socket, sys
with socket.socket() as probe:
    probe.settimeout(0.5)
    sys.exit(0 if probe.connect_ex(("127.0.0.1", int(sys.argv[1]))) == 0 else 1)
PY
}

frontend_sources_sha() {  # hash of everything that goes into the Next.js build
  "$PY_BOOT" - "$1" <<'PY'
import hashlib, os, sys
root, digest = sys.argv[1], hashlib.sha256()
for top in ("app", "components", "lib", "public", "scripts"):
    for folder, dirs, files in sorted(os.walk(os.path.join(root, top))):
        dirs.sort()
        for name in sorted(files):
            path = os.path.join(folder, name)
            digest.update(path.encode() + b"\0" + open(path, "rb").read())
for name in sorted(os.listdir(root)):
    path = os.path.join(root, name)
    if os.path.isfile(path) and not name.startswith("."):
        digest.update(path.encode() + b"\0" + open(path, "rb").read())
print(digest.hexdigest())
PY
}

wait_http() {  # wait_http URL SECONDS PID
  "$PY_BOOT" - "$1" "$2" "$3" <<'PY'
import os, sys, time, urllib.request
url, deadline, pid = sys.argv[1], time.time() + float(sys.argv[2]), int(sys.argv[3])
while time.time() < deadline:
    try:
        os.kill(pid, 0)
    except OSError:
        sys.exit(1)
    try:
        urllib.request.urlopen(url, timeout=3)
        sys.exit(0)
    except Exception:
        time.sleep(1)
sys.exit(1)
PY
}

for port in "$BACKEND_PORT" "$FRONTEND_PORT"; do
  if port_busy "$port"; then
    die "Port $port is already in use. Stop that program (see: lsof -i :$port) or run with BACKEND_PORT=... FRONTEND_PORT=..."
  fi
done

# --- configuration (local only) --------------------------------------------------------------------
ENV_FILE="$STATE/local.env"
if [ ! -f "$ENV_FILE" ]; then
  say "Generating local secrets in .local-dev/local.env"
  "$PY_BOOT" - "$ENV_FILE" <<'PY'
import secrets, sys
names = ["JWT_SECRET_KEY", "JWT_REFRESH_SECRET_KEY", "QR_SIGNING_SECRET_KEY", "OTP_SIGNING_SECRET"]
lines = ["# Local settings for ./run-local.sh. Never commit this file or reuse these values in production."]
lines += [f"{name}={secrets.token_urlsafe(48)}" for name in names]
lines += ["", "# Optional: uncomment to print a supplier GSTIN on local invoices or to try Razorpay test mode.",
          "# COMPANY_GSTIN=27AAPFU0939F1ZV", "# COMPANY_LEGAL_NAME=Dreams Advertisings",
          "# RAZORPAY_KEY_ID=rzp_test_xxxxxxxx", "# RAZORPAY_KEY_SECRET=xxxxxxxx", "# RAZORPAY_WEBHOOK_SECRET=xxxxxxxx"]
with open(sys.argv[1], "w", encoding="utf-8") as handle:
    handle.write("\n".join(lines) + "\n")
PY
  chmod 600 "$ENV_FILE"
fi
set -a
. "$ENV_FILE"
set +a

export APP_ENV="development"
export DATABASE_URL="sqlite:///$STATE/dreams_local.db"
export DEV_OTP_ECHO="true"
export DEV_OTP_BYPASS_CODE="${DEV_OTP_BYPASS_CODE:-123456}"  # ignored by the backend whenever APP_ENV is production
export FRONTEND_URL="http://localhost:$FRONTEND_PORT"
export CORS_ALLOWED_ORIGINS="http://localhost:$FRONTEND_PORT,http://127.0.0.1:$FRONTEND_PORT"
export BACKEND_INTERNAL_URL="http://127.0.0.1:$BACKEND_PORT/api/v1"
export AWS_S3_BUCKET_NAME="${AWS_S3_BUCKET_NAME:-}"
export PYTHONDONTWRITEBYTECODE=1
export NEXT_TELEMETRY_DISABLED=1

# --- dependencies ----------------------------------------------------------------------------------
VENV="$STATE/venv"
PY="$VENV/bin/python"
REQ_SHA="$(sha_of "$ROOT/backend/requirements.txt")"
if [ ! -x "$PY" ] || [ "$(cat "$VENV/.requirements.sha" 2>/dev/null || true)" != "$REQ_SHA" ]; then
  say "Installing backend dependencies into .local-dev/venv (first run takes a minute)"
  [ -x "$PY" ] || "$PY_BOOT" -m venv "$VENV"
  "$PY" -m pip install --quiet --disable-pip-version-check --upgrade pip
  "$PY" -m pip install --quiet --disable-pip-version-check -r "$ROOT/backend/requirements.txt"
  echo "$REQ_SHA" > "$VENV/.requirements.sha"
fi

LOCK_SHA="$(sha_of "$ROOT/frontend/package-lock.json")"
if [ ! -d "$ROOT/frontend/node_modules/next" ] || [ "$(cat "$STATE/npm.sha" 2>/dev/null || true)" != "$LOCK_SHA" ]; then
  say "Installing frontend dependencies (npm ci; first run takes a few minutes)"
  (cd "$ROOT/frontend" && npm ci --no-audit --no-fund --loglevel=error)
  echo "$LOCK_SHA" > "$STATE/npm.sha"
fi

# --- database --------------------------------------------------------------------------------------
if [ "$RESET" -eq 1 ]; then
  say "Resetting the local database"
  rm -f "$STATE/dreams_local.db" "$STATE/demo-accounts.txt"
fi
FIRST_RUN=0
[ -f "$STATE/dreams_local.db" ] || FIRST_RUN=1

say "Applying database migrations"
if ! (cd "$ROOT/backend" && "$PY" -m alembic upgrade head) >"$STATE/migrate.log" 2>&1; then
  tail -n 25 "$STATE/migrate.log" >&2
  die "Migration failed (full log: .local-dev/migrate.log)"
fi
(cd "$ROOT/backend" && "$PY" -m app.seed) >>"$STATE/migrate.log" 2>&1
if [ "$FIRST_RUN" -eq 1 ]; then
  say "Creating local demo accounts and reservable demo listings"
  (cd "$ROOT/backend" && "$PY" -m app.cli bootstrap-local-demo-accounts && "$PY" -m app.cli bootstrap-local-demo-listings) \
    >"$STATE/demo-accounts.txt" 2>&1 || { cat "$STATE/demo-accounts.txt" >&2; die "Demo data setup failed."; }
  chmod 600 "$STATE/demo-accounts.txt"
fi

# --- frontend build --------------------------------------------------------------------------------
if [ "$MODE" = "prod" ]; then
  SRC_SHA="$(frontend_sources_sha "$ROOT/frontend")"
  if [ ! -f "$ROOT/frontend/.next/standalone/server.js" ] || [ "$(cat "$STATE/build.sha" 2>/dev/null || true)" != "$SRC_SHA" ]; then
    say "Building the website (about a minute; skipped next time unless the code changes)"
    if ! (cd "$ROOT/frontend" && npm run build) >"$STATE/build.log" 2>&1; then
      tail -n 30 "$STATE/build.log" >&2
      die "Frontend build failed (full log: .local-dev/build.log)"
    fi
    echo "$SRC_SHA" > "$STATE/build.sha"
  fi
fi

# --- start -----------------------------------------------------------------------------------------
PIDS=""
cleanup() {
  trap - INT TERM EXIT
  if [ -n "$PIDS" ]; then
    # shellcheck disable=SC2086
    kill $PIDS 2>/dev/null || true
    wait 2>/dev/null || true
  fi
  printf '\n'
  say "Stopped. Data is kept in .local-dev/ (run with --reset to start fresh)."
}
trap 'cleanup; exit 0' INT TERM
trap cleanup EXIT

say "Starting the API on http://127.0.0.1:$BACKEND_PORT"
(cd "$ROOT/backend" && exec "$PY" -m uvicorn app.api.routes:app --host 127.0.0.1 --port "$BACKEND_PORT" --log-level warning) \
  >"$STATE/backend.log" 2>&1 &
BACKEND_PID=$!
PIDS="$BACKEND_PID"
if ! wait_http "http://127.0.0.1:$BACKEND_PORT/api/v1/ready" 90 "$BACKEND_PID"; then
  tail -n 30 "$STATE/backend.log" >&2
  die "The API did not start (full log: .local-dev/backend.log)"
fi

(cd "$ROOT/backend" && exec "$PY" -m app.workers.worker --local) >"$STATE/worker.log" 2>&1 &
PIDS="$PIDS $!"

say "Starting the website on http://localhost:$FRONTEND_PORT"
if [ "$MODE" = "dev" ]; then
  (cd "$ROOT/frontend" && exec node node_modules/next/dist/bin/next dev -p "$FRONTEND_PORT" -H 127.0.0.1) \
    >"$STATE/frontend.log" 2>&1 &
else
  (cd "$ROOT/frontend" && PORT="$FRONTEND_PORT" HOSTNAME="127.0.0.1" exec node .next/standalone/server.js) \
    >"$STATE/frontend.log" 2>&1 &
fi
FRONTEND_PID=$!
PIDS="$PIDS $FRONTEND_PID"
if ! wait_http "http://127.0.0.1:$FRONTEND_PORT/" 180 "$FRONTEND_PID"; then
  tail -n 30 "$STATE/frontend.log" >&2
  die "The website did not start (full log: .local-dev/frontend.log)"
fi

PASSWORD="$(sed -n 's/^Temporary password.*: //p' "$STATE/demo-accounts.txt" 2>/dev/null || true)"
cat <<EOF

  DreamsAdverstings is running
  ----------------------------------------------------------------------
  Website      http://localhost:$FRONTEND_PORT
  Sign in      http://localhost:$FRONTEND_PORT/auth/signin
  API docs     http://127.0.0.1:$BACKEND_PORT/api/v1/docs

  Local demo sign-ins (also in .local-dev/demo-accounts.txt)
    customer@example.com   Customer tab
    vendor@example.com     Vendor tab
    staff@example.com      Staff tab   + code ${DEV_OTP_BYPASS_CODE}
    owner@example.com      Owner tab   + code ${DEV_OTP_BYPASS_CODE}
    password               ${PASSWORD:-see .local-dev/demo-accounts.txt}

  Logs: .local-dev/backend.log, frontend.log, worker.log
  Press Ctrl+C to stop.
EOF

while kill -0 "$BACKEND_PID" 2>/dev/null && kill -0 "$FRONTEND_PID" 2>/dev/null; do
  sleep 2
done
warn "A service stopped unexpectedly; check the logs in .local-dev/."
exit 1
