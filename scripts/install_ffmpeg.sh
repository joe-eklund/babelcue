#!/usr/bin/env bash
# For CI: install the ffmpeg and ffprobe that the Dockerfile ships. Faster than apt,
# and the tests then use the same version as the image.
set -euo pipefail
cd "$(dirname "$0")/.."
image=$(sed -n 's/^FROM \(.*\) AS ffmpeg$/\1/p' Dockerfile)
container=$(docker create "$image" none)
for tool in ffmpeg ffprobe; do sudo docker cp "$container:/$tool" /usr/local/bin/; done
docker rm "$container" >/dev/null
ffmpeg -version | head -1
