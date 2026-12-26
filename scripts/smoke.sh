#!/usr/bin/env bash
# Build and start the stack, scan generated videos, and check the results.
#   scripts/smoke.sh docker compose -f docker-compose.yml -f compose.build.yml
#   scripts/smoke.sh podman-compose -f docker-compose.yml -f compose.build.yml -f compose.podman.yml
# Uses its own project name, port and database, so it does not touch a running stack.
set -euo pipefail
cd "$(dirname "$0")/.."
[ $# -gt 0 ] || { sed -n '2,5p' "$0"; exit 2; }

work=$(mktemp -d "$PWD/.smoke.XXXXXX")
export COMPOSE_PROJECT_NAME=babelcue-smoke BABELCUE_IMAGE=localhost/babelcue:smoke
export POSTGRES_PASSWORD=smoke MEDIA_DIR=$work/media MEDIA_PATHS=/media BIND_ADDR=127.0.0.1
export PORT=${SMOKE_PORT:-18080} PUID=$(id -u) PGID=$(id -g) DATABASE_URL=
url=http://127.0.0.1:$PORT

finish() {
  code=$?
  [ $code = 0 ] || "$@" logs || true
  "$@" down -v >/dev/null 2>&1 || true
  rm -rf "$work"
  [ $code = 0 ] && echo "smoke test passed" || echo "smoke test FAILED"
  exit $code
}
trap 'finish "$@"' EXIT

wait_for() { # description, command...
  local what=$1; shift
  for _ in $(seq 60); do "$@" >/dev/null 2>&1 && return; sleep 1; done
  echo "timed out waiting for $what" >&2
  return 1
}

mkdir "$MEDIA_DIR"
uv run python - "$MEDIA_DIR" <<'PY'
import sys
from pathlib import Path
from tests.media import Library, Sub
library = Library(Path(sys.argv[1]))
library.video("Forced (2001).mkv", subs=[Sub(), Sub(events=4, forced=True)])
library.video("Full (2001).mkv", subs=[Sub()])
library.video("Images (2001).mkv", subs=[Sub(codec="pgs")])
PY

"$@" build api
"$@" up -d
wait_for "the api" curl -sf "$url/healthz"
curl -sf "$url/" | grep -q '<title>Babelcue</title>'
while read -r file type; do
  got=$(curl -sf -o "$work/file" -w '%{content_type}' "$url/$file")
  [ "$got" = "$type" ] || { echo "$file was served as $got, not $type" >&2; exit 1; }
  cmp "$work/file" "frontend/public/$file"
done <<'FILES'
favicon.svg image/svg+xml
favicon.ico image/x-icon
apple-touch-icon.png image/png
icon-192.png image/png
icon-512.png image/png
site.webmanifest application/manifest+json
FILES
# Nothing asks for a scan here: a new install starts its first one by itself.
counts='"BITMAP_ONLY":1,"UNKNOWN":0,"DERIVABLE":1,"FIXABLE_UNTAGGED":0,"NOT_APPLICABLE":0,"OK_TAGGED":1'
finished() { curl -sf "$url/api/overview" | grep -qF "$counts"; }
wait_for "the scan results" finished
