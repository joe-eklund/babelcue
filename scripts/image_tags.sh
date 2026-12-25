#!/usr/bin/env bash
# Print the version and Docker tags to publish for a git ref, as GitHub Actions outputs.
#   scripts/image_tags.sh refs/heads/master      -> edge
#   scripts/image_tags.sh refs/tags/v2026.12.0   -> 2026.12.0 2026.12 latest
set -euo pipefail
cd "$(dirname "$0")/.."
ref=${1:?give a git ref}
current=$(sed -n 's/^version = "\(.*\)"$/\1/p' pyproject.toml)

case $ref in
  refs/heads/master)
    echo "version=edge"
    echo "tags=edge"
    ;;
  refs/tags/v*)
    version=${ref#refs/tags/v}
    if ! [[ $version =~ ^20[0-9]{2}\.([1-9]|1[0-2])\.(0|[1-9][0-9]*)$ ]]; then
      echo "$version is not YEAR.MONTH.NUMBER, such as 2026.12.0" >&2
      exit 1
    fi
    if [ "$version" != "$current" ]; then
      echo "the tag says $version but pyproject.toml says $current" >&2
      exit 1
    fi
    echo "version=$version"
    echo "tags=$version ${version%.*} latest"
    ;;
  *)
    echo "nothing is published for $ref" >&2
    exit 1
    ;;
esac
