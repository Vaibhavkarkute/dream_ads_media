#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

# Remove generated artifacts only; preserve local .env files and all source data.
find . -type d \( -name __pycache__ -o -name .pytest_cache -o -name .next -o -name node_modules -o -name .terraform \) -prune -exec rm -rf {} +
find . -type f \( -name '*.pyc' -o -name '*.pyo' -o -name '.DS_Store' \) -delete
if [[ -d docs/legacy-reference ]]; then rm -f docs/legacy-reference/*.html; rmdir docs/legacy-reference 2>/dev/null || true; fi

# Stop if a real environment file is tracked; never delete or print it.
if git ls-files --error-unmatch .env >/dev/null 2>&1 || git ls-files | rg -q '^\.env\.'; then
  echo 'Tracked environment file detected. Remove it from the index, rotate credentials, and consider history cleanup.' >&2
  echo 'Use: git rm --cached -- .env .env.production (adjust paths after reviewing git ls-files)' >&2
  echo 'If secrets were pushed: use git filter-repo with a reviewed replacement plan, then rotate every exposed secret.' >&2
  exit 1
fi

echo 'Generated artifacts removed. Local environment files were preserved.'
