#!/usr/bin/env bash
# Start the API and the UI. Ctrl-C stops both.
set -euo pipefail
cd "$(dirname "$0")"

API_PORT="${API_PORT:-8002}"
UI_PORT="${UI_PORT:-5175}"

have() { command -v "$1" >/dev/null 2>&1; }

# --- Python -----------------------------------------------------------------
if [ ! -d .venv ]; then
  PY=""
  for c in python3.13 python3.12 python3.11 python3; do
    if have "$c" && "$c" -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)" 2>/dev/null; then
      PY="$c"; break
    fi
  done
  [ -n "$PY" ] || { echo "Need Python >= 3.11 (brew install python@3.13)." >&2; exit 1; }
  echo "Creating .venv with $PY…"
  "$PY" -m venv .venv
  ./.venv/bin/pip install --quiet --upgrade pip
  ./.venv/bin/pip install --quiet -r requirements.txt
fi

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from the template — add your free Gemini key to it."
fi

# --- Node -------------------------------------------------------------------
have npm || { echo "Need Node.js and npm for the UI (https://nodejs.org)." >&2; exit 1; }
[ -d frontend/node_modules ] || (echo "Installing UI dependencies…"; cd frontend && npm install --silent)

# --- Run --------------------------------------------------------------------
cleanup() { kill 0 2>/dev/null || true; }
trap cleanup EXIT INT TERM

./.venv/bin/python -m uvicorn backend.app:app --host 127.0.0.1 --port "$API_PORT" &
(cd frontend && npm run dev -- --port "$UI_PORT") &

sleep 2
cat <<EOF

  Listing Lens is starting.

  UI    http://localhost:$UI_PORT
  API   http://localhost:$API_PORT/docs

EOF
wait
