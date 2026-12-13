#!/usr/bin/env bash
# Builds the image, starts it beside anything already running, runs all 12 samples and compares the outcomes.
#   scripts/docker-smoke-test.sh        saved readings, about a minute after the build
#   scripts/docker-smoke-test.sh ai     with the real model on the processor (slow) - or set COMPOSE_FILE for a GPU
set -euo pipefail
cd "$(dirname "$0")/.."
export COMPOSE_PROJECT_NAME=invoice-intake-test PORT="${PORT:-8123}" ACCOUNTING_PORT="${ACCOUNTING_PORT:-8124}"
url="http://localhost:$PORT"

finish() {
  code=$?
  [ "$code" -eq 0 ] || docker compose logs --tail 60 app accounting
  docker compose down --remove-orphans > /dev/null 2>&1 || true
  # Only the test's own results. The downloaded model is kept for the next run.
  docker volume rm invoice-intake-test_data > /dev/null 2>&1 || true
  exit "$code"
}
trap finish EXIT

if [ "${1:-}" = ai ]; then
  docker compose up --build --detach --wait app
else
  READER=recorded docker compose up --build --detach --wait --no-deps accounting app
fi

docker compose exec -T app python - <<'PY'
import json, os, sys, time, urllib.request

def call(path, method="GET", data=None):
    request = urllib.request.Request(f"http://127.0.0.1:8000{path}", method=method, data=data)
    return json.load(urllib.request.urlopen(request, timeout=60))

assert os.getuid() != 0, "runs as root"
running = lambda: [d for d in call("/api/invoices") if d["status"] in ("queued", "reading", "read")]
for doc in call("/api/invoices"):
    while len(running()) >= 3:
        time.sleep(0.5)
    call(f"/api/invoices/{doc['id']}/run", "POST", b"")
while running():
    time.sleep(0.5)
docs = call("/api/invoices")
got = {d["filename"][8:10]: d["status"] for d in docs}
held = {"04", "07", "08", "09", "10"}
wrong = {k: v for k, v in got.items() if v != ("review" if k in held else "registered")}
print(*(f"{d['filename']}  {d['status']:<10}  {d['took']} s  {d['reader']}" for d in docs), sep="\n")
sys.exit(f"unexpected outcome: {wrong}" if wrong or len(got) != 12 else 0)
PY
curl -fsS "$url" | grep -q '<div id="root">' || { echo "the screen does not load"; exit 1; }
echo "OK: 7 registered, 5 held, screen loads"
