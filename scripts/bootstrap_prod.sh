#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
COMPOSE=(docker compose --env-file .env -f docker-compose.prod.yml)

if [[ ! -f .env ]]; then
  echo "Missing .env. Populate it from the deployment secret store; do not commit it." >&2
  exit 1
fi
if ! command -v docker >/dev/null || ! docker compose version >/dev/null; then
  echo "Docker Engine and Docker Compose v2 are required." >&2
  exit 1
fi

# Compose validates required runtime configuration without printing expanded values.
"${COMPOSE[@]}" config --quiet
echo "Starting the database and Redis dependencies..."
"${COMPOSE[@]}" up -d postgres redis

echo "Creating a pre-migration database backup..."
BACKUP_DIR="${BACKUP_DIR:-$ROOT_DIR/backups}"
umask 077
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
BACKUP_FILE="$BACKUP_DIR/dreamsadverstings-$(date -u +%Y%m%dT%H%M%SZ).dump"
"${COMPOSE[@]}" exec -T postgres sh -lc 'pg_dump --format=custom --no-owner --username="$POSTGRES_USER" "$POSTGRES_DB"' > "$BACKUP_FILE"
chmod 600 "$BACKUP_FILE"
echo "Backup created: $BACKUP_FILE"

echo "Running the single release migration job..."
"${COMPOSE[@]}" run --rm migrate

if [[ "${BOOTSTRAP_OWNER:-false}" == "true" ]]; then
  echo "Provisioning the initial owner once..."
  "${COMPOSE[@]}" run --rm backend python -m app.cli bootstrap-owner
fi

echo "Starting production services..."
"${COMPOSE[@]}" up -d --remove-orphans

FRONTEND_ORIGIN="$("${COMPOSE[@]}" exec -T backend printenv FRONTEND_URL | tr -d '\r')"
HEALTH_URL="${FRONTEND_ORIGIN%/}/api/v1/ready"
for attempt in $(seq 1 30); do
  if curl --fail --silent --show-error "$HEALTH_URL" >/dev/null; then
    echo "Readiness check passed: $HEALTH_URL"
    exit 0
  fi
  sleep 2
done

echo "Deployment did not become ready. Collect service logs and roll back to the previous image revision." >&2
"${COMPOSE[@]}" ps >&2
exit 1
