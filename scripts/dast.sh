#!/usr/bin/env bash
# Tests a running copy from the outside with ZAP (https://www.zaproxy.org), which looks for security problems.
#   scripts/dast.sh quick http://127.0.0.1:8000 /openapi.json   only looks
#   scripts/dast.sh full  http://127.0.0.1:8000 /openapi.json   also attacks: only for a throwaway copy
# Fails on every finding that .zap/rules.tsv does not explain.
set -uo pipefail
cd "$(dirname "$0")/.."
[ $# = 3 ] && [[ $1 =~ ^(quick|full)$ ]] || { sed -n '2,5p' "$0"; exit 2; }
mode=$1 url=$2 api=$3
[[ $url =~ ^http://(127\.0\.0\.1|localhost)(:|/|$) ]] || { echo "Only for a copy on this computer." >&2; exit 2; }

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp .zap/rules.tsv "$work" && chmod -R a+rwX "$work" # ZAP runs as another user
docker pull -q ghcr.io/zaproxy/zaproxy:stable
zap() { docker run --rm --network host -v "$work:/zap/wrk" ghcr.io/zaproxy/zaproxy:stable "$@" -c rules.tsv; }

# The pages and the API at the same time: a full scan of both takes a while.
if [ "$mode" = quick ]; then
  zap zap-baseline.py -t "$url" -m 1 > "$work/pages.txt" 2>&1 & pages=$!
  zap zap-api-scan.py -t "$url$api" -f openapi -S > "$work/api.txt" 2>&1 & endpoints=$!
else
  zap zap-full-scan.py -t "$url" -m 3 > "$work/pages.txt" 2>&1 & pages=$!
  zap zap-api-scan.py -t "$url$api" -f openapi > "$work/api.txt" 2>&1 & endpoints=$!
fi
failed=0
wait $pages || failed=1
wait $endpoints || failed=1
for part in pages api; do
  echo "== $part"
  grep -vE '^PASS: ' "$work/$part.txt"
done
exit $failed
