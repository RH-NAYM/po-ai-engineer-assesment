#!/usr/bin/env bash
# Deletes every result, so that the next start begins from zero: the database with its history and runs, the page
# images, the invoices added by hand, and what the mock accounting system holds.
#   ./reset.sh          asks first
#   ./reset.sh --yes    does not ask
# Kept: the samples in invoices/, your .env, the installed packages and the AI model.
set -euo pipefail
cd "$(dirname "$0")"

case "${1:-}" in
  ""|-y|--yes) ;;
  -h|--help) sed -n '2,6p' "$0" | sed 's/^# //'; exit 0 ;;
  *) echo "Unknown option: $1 (only --yes is possible)"; exit 2 ;;
esac

project="${COMPOSE_PROJECT_NAME:-invoice-intake}"
volume="${project}_data"
containers=""
in_docker=no
if command -v docker > /dev/null && docker info > /dev/null 2>&1; then
  containers=$(docker ps -aq --filter "label=com.docker.compose.project=$project")
  if docker volume inspect "$volume" > /dev/null 2>&1; then in_docker=yes; fi
fi

# The app keeps the database open, and deleting it under a running app would only half work
if command -v pgrep > /dev/null && pgrep -f '^\.venv/bin/python -m uvicorn app\.main:app' > /dev/null; then
  echo "The app is running. Stop it with Ctrl+C where you started it, then run ./reset.sh again."; exit 1
fi

if [ ! -d data ] && [ "$in_docker" = no ] && [ -z "$containers" ]; then echo "Nothing to delete."; exit 0; fi

echo "This deletes for good:"
if [ -d data ]; then echo "  - data/ ($(du -sh data | cut -f1)), the results of ./run.sh"; fi
if [ "$in_docker" = yes ]; then echo "  - the Docker volume $volume, the results of ./docker-start.sh"; fi
if [ -n "$containers" ]; then echo "  The Docker containers are stopped. The AI model stays."; fi
if [ -z "${1:-}" ]; then
  printf 'Continue? [y/N] '
  read -r answer || answer=""
  case "$answer" in y|Y|yes|Yes) ;; *) echo "Nothing was deleted."; exit 0 ;; esac
fi

if [ -n "$containers" ]; then docker compose -p "$project" down; fi # also empties the mock, which only keeps records in memory
if [ "$in_docker" = yes ]; then docker volume rm "$volume" > /dev/null; fi
rm -rf data

# A mock accounting system somebody started by hand would still know the old invoices and call every one a duplicate
if curl -fsS --max-time 2 http://localhost:8080/health 2> /dev/null | grep -q registered_invoices; then
  curl -fsS -X DELETE -H "X-API-Key: ${ACCOUNTING_API_KEY:-demo-key-1234}" http://localhost:8080/invoices > /dev/null
  echo "Emptied the mock accounting system on port 8080."
fi

echo "Done. Start again with ./run.sh or ./docker-start.sh"
