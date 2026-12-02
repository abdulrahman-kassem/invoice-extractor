#!/usr/bin/env bash
# End-to-end check: start the API, extract three invoices, print the results.
set -euo pipefail
cd "$(dirname "$0")/.."

PORT="${PORT:-8000}"
BASE="http://127.0.0.1:${PORT}"
TMP="$(mktemp -d)"
trap 'kill "$SERVER_PID" 2>/dev/null || true; rm -rf "$TMP"' EXIT

python -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT" --log-level warning &
SERVER_PID=$!
for _ in $(seq 1 60); do
  if curl -sf "${BASE}/health" >/dev/null; then break; fi
  sleep 0.25
done

echo "== GET /health"
curl -s "${BASE}/health" | python -m json.tool

echo
echo "== POST /extract  (English invoice as a JSON body)"
python -c 'import json; print(json.dumps({"text": open("samples/invoice_01_en.txt", encoding="utf-8").read()}))' > "$TMP/payload.json"
curl -s -X POST "${BASE}/extract" -H 'Content-Type: application/json' \
  --data-binary @"$TMP/payload.json" | python -m json.tool --no-ensure-ascii

echo
echo "== POST /extract/file  (Arabic invoice uploaded as a file)"
curl -s -X POST "${BASE}/extract/file" -F "file=@samples/invoice_02_ar.txt" \
  | python -c 'import json,sys
d = json.load(sys.stdin)
keep = ("vendor", "invoice_number", "issue_date", "due_date", "currency", "total", "needs_review", "confidence")
print(json.dumps({k: d[k] for k in keep}, ensure_ascii=False, indent=2))'

echo
echo "== python -m app.cli samples/ --summary"
python -m app.cli samples/ --summary

echo
echo "== Invoice whose totals do not add up"
python -m app.cli samples/invoice_03_mismatch.txt | python -c 'import json,sys
d = json.load(sys.stdin)
print("needs_review:", d["needs_review"], "| confidence:", d["confidence"])
for check in d["checks"]:
    if not check["passed"]:
        print("failed:", check["name"], "-", check["detail"])'
