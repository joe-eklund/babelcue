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
zap() { docker run --rm --network host -v "$work:/zap/wrk" ghcr.io/zaproxy/zaproxy:stable "$@" -c rules.tsv; }

failed=0
if [ "$mode" = quick ]; then
  zap zap-baseline.py -t "$url" -m 1 || failed=1
  zap zap-api-scan.py -t "$url$api" -f openapi -S || failed=1
else
  zap zap-full-scan.py -t "$url" -m 3 || failed=1
  zap zap-api-scan.py -t "$url$api" -f openapi || failed=1
fi
exit $failed
