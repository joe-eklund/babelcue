<!-- This logo has its own background, so it suits light and dark themes without a script. -->
<img src="docs/babelcue-brand/logo-on-navy.svg" alt="Babelcue" width="320">

[![Build status](https://img.shields.io/github/actions/workflow/status/joe-eklund/babelcue/ci.yml?branch=master&label=build)](https://github.com/joe-eklund/babelcue/actions/workflows/ci.yml?query=branch%3Amaster)
[![Known vulnerabilities in the image](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fjoe-eklund%2Fbabelcue%2Fbadges%2Fvulnerabilities.json)](https://github.com/joe-eklund/babelcue/tree/badges)
[![Docker pulls](https://img.shields.io/docker/pulls/joeeklund/babelcue)](https://hub.docker.com/r/joeeklund/babelcue)
[![Image size](https://img.shields.io/docker/image-size/joeeklund/babelcue/edge)](https://hub.docker.com/r/joeeklund/babelcue/tags)
[![License](https://img.shields.io/github/license/joe-eklund/babelcue)](LICENSE)

Babelcue scans a video library, finds files that lack forced subtitles, and shows them in a
dashboard. It never changes your media: the folder is mounted read-only.

This is Phase 1: scanning, classification and the dashboard. It does not yet analyze audio or
write subtitle files.

> [!NOTE]
> This project is built with [Claude Code](https://claude.com/claude-code), Anthropic's AI coding tool.

## Features

Planned features may change.

| Feature | Phase | Status |
| --- | --- | --- |
| Resumable library scans that only re-read changed files | 1 | Implemented |
| Forced subtitle status for each file, with reasons | 1 | Implemented |
| Detection of subtitle files next to a video | 1 | Implemented |
| Dashboard by movie and series, with search, filters and CSV export | 1 | Implemented |
| Dismissing files and correcting their status or language | 1 | Implemented |
| Docker and rootless Podman support | 1 | Implemented |
| Extracting forced tracks that are not marked as forced | 1.5 | Planned |
| Review page to approve subtitles before they are written | 1.5 | Planned |
| Sonarr and Radarr import (optional) | 2 | Planned |
| Spoken languages from TMDB (optional) | 2 | Planned |
| Hints from a community Google Sheet (optional) | 2 | Planned |
| Finding the outlier episodes in a series | 2 | Planned |
| Detecting foreign speech in the audio, with optional GPU support | 3 | Planned |
| Creating forced subtitle files from full text tracks | 4 | Planned |
| Detecting subtitles for on-screen text, such as signs | 5 | Planned |
| Handing missing subtitles to Bazarr | 5 | Planned |
| More support for image subtitles (PGS) | 5 | Planned |

## Quick start

You need Docker with Compose, or rootless Podman with `podman-compose`.

```sh
mkdir babelcue && cd babelcue
from=https://raw.githubusercontent.com/joe-eklund/babelcue/master
curl -fsSL -O $from/docker-compose.yml -O $from/compose.podman.yml -o .env $from/.env.example
```

In `.env`, set `POSTGRES_PASSWORD`, `MEDIA_DIR`, `PUID` and `PGID`. Then start it:

```sh
docker compose up -d
# or: podman-compose -f docker-compose.yml -f compose.podman.yml up -d
```

Open <http://localhost:8080>. The first scan starts by itself. **There is no login**, so read
[how to open it to other devices](https://docs.babelcue.com/install/#open-it-from-other-devices) first.

## Documentation

Everything else is at **[docs.babelcue.com](https://docs.babelcue.com/)**:

- [Install](https://docs.babelcue.com/install/), with Portainer, several libraries and image tags
- [Settings](https://docs.babelcue.com/settings/)
- [Update and back up](https://docs.babelcue.com/update/)
- [How scans work](https://docs.babelcue.com/scans/)
- [Results and statuses](https://docs.babelcue.com/results/)
- [Troubleshooting](https://docs.babelcue.com/troubleshooting/)

## Build it yourself

The base images come from Docker Hardened Images, so building needs a free Docker account. Leave
`BABELCUE_IMAGE` unset, and build on the machine that runs it: an image built on an Apple Silicon Mac
does not run on an amd64 server.

```sh
git clone https://github.com/joe-eklund/babelcue.git && cd babelcue
docker login dhi.io      # or: podman login dhi.io
cp .env.example .env     # then set POSTGRES_PASSWORD, MEDIA_DIR, PUID and PGID
docker compose -f docker-compose.yml -f compose.build.yml up -d --build
```

With Podman, the last step is:

```sh
podman-compose -f docker-compose.yml -f compose.build.yml -f compose.podman.yml up -d --build --force-recreate
```

## Security scans

[Docker Scout](https://docs.docker.com/scout/) checks the `edge` image for known vulnerabilities after
every change and once a day. The badge at the top shows the result and links to the list.

**The one low vulnerability it lists is a false alarm.**
[GHSA-xmj3-9gf7-h52w](https://github.com/advisories/GHSA-xmj3-9gf7-h52w) is in the file
`setuptools/wheel.py`, which is not in what the scanner found: a single module of `setuptools` 70.3.0
that `pip` bundles. `pip` lists it as the whole package. The full `setuptools` in the image is a newer
version with the fix. Both come with the
[Docker Hardened Image for Python](https://hub.docker.com/hardened-images/catalog/dhi/python) that
Babelcue is built on, and the newest `pip` still bundles this version, so there is no update to install.

Docker explains the same finding for
[another of its images](https://github.com/docker-hardened-images/advisories/blob/24935ea109ed332ee05de23cbdabc1b628626ff4/vex/miniconda3/dhi-miniconda3.vex.json),
but has not done so for the Python image yet. Once it does, the finding leaves the list by itself:

> The copy of setuptools that pip vendors (pip/_vendor/pkg_resources) contains only pkg_resources and
> no setuptools/wheel.py, so the vulnerable code is not present in this image.

Other scanners may also report CVE-2025-47273 and CVE-2026-59890 for the same module. Both are false
alarms too. Docker's explanation for its image:

> pip vendors only a stripped pkg_resources tree derived from setuptools 70.3.0 and does not ship
> setuptools/package_index.py where this path-traversal flaw lives.

It is in Docker's [published statements for Python](https://github.com/docker-hardened-images/advisories/blob/ac44032aa9384ede490da954579d2a8033fb906d/vex/python/dhi-python.vex.json)
(search for `setuptools@70.3.0`). Docker Scout applies them to images built on Docker's when they are
[published with provenance and an SBOM](https://docs.docker.com/dhi/how-to/scan/#build-child-images-with-provenance-attestations),
as Babelcue's are.

## Develop

Needs [uv](https://docs.astral.sh/uv/), Node 24, ffmpeg, and a throwaway PostgreSQL:

```sh
podman run -d --name babelcue-test-db -p 127.0.0.1:55432:5432 -e POSTGRES_PASSWORD=test \
  --tmpfs /var/lib/postgresql docker.io/library/postgres:18

uv sync
uv run pytest -n 6                 # unit and integration tests
uv run pytest -m scale -n 0 -s     # response times with 100,000 files
uv run pytest -m browser           # the pages in a browser; see tests/test_browser.py
uv run ruff check .
uv run --only-group docs zensical serve   # the documentation, from docs/
cd frontend && npm ci && npm run dev   # proxies /api to localhost:8080

# The whole stack, with either engine
scripts/smoke.sh docker compose -f docker-compose.yml -f compose.build.yml
scripts/smoke.sh podman-compose -f docker-compose.yml -f compose.build.yml -f compose.podman.yml
```

A change that users notice also changes `docs/`. Merging to `master` updates docs.babelcue.com.

After changing `app/models.py`, create a migration with
`DATABASE_URL=… uv run alembic revision --autogenerate -m "what changed"`.

CI needs the repository secrets `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` to pull the base images
and publish Babelcue's own image. The token needs Read & Write permissions.

### Release

Versions are `YEAR.MONTH.NUMBER`, without a leading zero: `2026.12.0`, then `2026.12.1`. Once all
checks pass, CI publishes an image for amd64 and arm64 to Docker Hub:

| Git push | Docker tags |
| --- | --- |
| Merge to `master` | `edge` |
| Tag `v2026.12.0` | `2026.12.0`, `2026.12`, `latest` |

To release, set `version` in `pyproject.toml`, run `uv lock`, and merge that. Then tag it:

```sh
git switch master && git pull
git tag v2026.12.0 && git push origin v2026.12.0
```

The image includes ffmpeg and ffprobe (GPL) from
[wader/static-ffmpeg](https://github.com/wader/static-ffmpeg).

After the first release, change the default image in `docker-compose.yml` from `edge` to `latest`, and
the text about it in `docs/install.md`, `docs/settings.md` and `.env.example`.

Put breaking changes first in the release notes, because the version number does not show them.
