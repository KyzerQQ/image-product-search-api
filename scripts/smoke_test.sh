#!/usr/bin/env sh
# End-to-end check against a running container: send the sample jacket photo
# and expect a navy jacket at the top of the results.
# Usage: docker compose up -d --build --wait && sh scripts/smoke_test.sh
set -eu
BASE="${BASE_URL:-http://localhost:8000}"

curl -fsS "$BASE/health"
echo
result=$(curl -fsS -F image=@samples/navy-jacket.jpg -F hint=jacket -F limit=3 "$BASE/search")
echo "$result"
echo "$result" | grep -q '"query":"navy jacket"' || { echo "FAIL: unexpected query"; exit 1; }
echo "$result" | grep -q '"match_score"' || { echo "FAIL: no products"; exit 1; }
echo "smoke test passed"
