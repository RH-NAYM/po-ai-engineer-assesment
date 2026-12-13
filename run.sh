#!/usr/bin/env bash
# Starts everything: the accounting API (mock), the intake server and the review screen.
#   ./run.sh           processed invoices are kept, so only new files are read
#   ./run.sh --fresh   delete them and read everything again
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -f .venv/.ready ] || [ requirements.txt -nt .venv/.ready ]; then
  PYTHON="${PYTHON:-python3}"
  "$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 10))' \
    || { echo "Python 3.10 or newer is needed. ./install.sh can install it."; exit 1; }
  echo "Installing Python packages into .venv (first run only, about a minute)..."
  "$PYTHON" -m venv .venv
  .venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt
  touch .venv/.ready
fi

[ "${1:-}" = "--fresh" ] && rm -rf data

api_pid=""
trap '[ -n "$api_pid" ] && kill "$api_pid" 2>/dev/null || true' EXIT

healthy() { .venv/bin/python -c 'import urllib.request as u; u.urlopen("http://localhost:8080/health", timeout=2)' 2>/dev/null; }
if healthy; then
  echo "Using the accounting API already running on port 8080."
else
  .venv/bin/python accounting_api.py > /dev/null &
  api_pid=$!
  for _ in 1 2 3 4 5 6 7 8 9 10; do healthy && break; sleep 0.5; done
  healthy || { echo "The accounting API did not start. Is port 8080 in use?"; exit 1; }
  # The mock API starts empty every time. Tell the server to put our registered invoices back.
  export ACCOUNTING_WAS_RESET=1
fi

PORT="${PORT:-$(.venv/bin/python -c 'from app import config; import os; print(os.getenv("PORT") or 8000)')}"
echo
echo "  Review screen:  http://localhost:$PORT"
echo "  Stop:           Ctrl+C"
echo
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT" --log-level warning
