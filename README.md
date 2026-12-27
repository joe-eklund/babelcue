<!-- This logo has its own background, so it suits light and dark themes without a script. -->
<img src="docs/babelcue-brand/logo-on-navy.svg" alt="Babelcue" width="320">

[![Build status](https://img.shields.io/github/actions/workflow/status/joe-eklund/babelcue/ci.yml?branch=master&label=build)](https://github.com/joe-eklund/babelcue/actions/workflows/ci.yml?query=branch%3Amaster)
[![Known vulnerabilities in the image](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fjoe-eklund%2Fbabelcue%2Fbadges%2Fvulnerabilities.json)](https://github.com/joe-eklund/babelcue/tree/badges)
[![Docker pulls](https://img.shields.io/docker/pulls/joeeklund/babelcue)](https://hub.docker.com/r/joeeklund/babelcue)
[![Image size](https://img.shields.io/docker/image-size/joeeklund/babelcue/edge)](https://hub.docker.com/r/joeeklund/babelcue/tags)
[![License](https://img.shields.io/github/license/joe-eklund/babelcue)](LICENSE)

Babelcue scans a video library, finds files that lack forced subtitles, and shows them in a
dashboard. It never changes your media: the folder is mounted read-only.

This is Phase 1: scanning, classification and the dashboard. It does not yet analyse audio or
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

## Install

You need Docker with Compose, or rootless Podman (4.4 or later) with `podman-compose` (1.6 or later).

Download the compose files and the settings:

```sh
mkdir babelcue && cd babelcue
from=https://raw.githubusercontent.com/joe-eklund/babelcue/master
curl -fsSL -O $from/docker-compose.yml -O $from/compose.podman.yml -o .env $from/.env.example
```

In `.env`, set `POSTGRES_PASSWORD`, `MEDIA_DIR`, `PUID` and `PGID`. Then start it with Docker:

```sh
docker compose up -d
```

Or with rootless Podman:

```sh
podman-compose -f docker-compose.yml -f compose.podman.yml up -d
```

Open <http://localhost:8080>. The first scan starts by itself.

This downloads the image from [Docker Hub](https://hub.docker.com/r/joeeklund/babelcue), for amd64 or
arm64. To use another tag than `edge`, set `BABELCUE_IMAGE` in `.env`, such as
`docker.io/joeeklund/babelcue:2026.12.0`.

| Tag | Contents |
| --- | --- |
| `edge` | The newest code. The default, and the only tag until the first release |
| `latest` | The newest release |
| `2026.12.0` | One release, which never changes |

In Portainer, paste `docker-compose.yml` into a new stack and add the settings from `.env` as environment
variables. To update, choose **Update the stack** with **Re-pull image** turned on.

### Your language

Babelcue checks the subtitles that you need. Set the languages you understand in `.env`; the default is
English. The first one a video has audio in counts, unless its default audio is already one of them.

```sh
MY_LANGUAGES=en,fr
```

| The video has | You need |
| --- | --- |
| Audio in one of your languages, even if it is not the default | A forced subtitle in that language, for the foreign parts |
| No audio in your languages | A full subtitle in one of them, marked as forced or not |

If you would rather watch videos in their original language than dubbed, set `PREFER_ORIGINAL_AUDIO=true`. You
then need a full subtitle whenever the default audio is not in one of your languages.

Subtitles in other languages are never reported as missing. After a change, start the stack again: the
results are updated without reading the files again.

### Automatic rescans

Babelcue looks for new, changed and removed files every 6 hours, and whenever you press **Rescan**. Only
new or changed files are read again, so a rescan is much quicker than the first scan.
The time counts from the end of the last scan, and a rescan waits until every file found is read.
The overview shows when the next one starts.

**Pause**, next to it, stops all reading until you press **Continue**, also after a restart. Automatic
rescans wait too. Files that were read stay read; only a file whose subtitle lines are being counted
starts over.

To change how often it runs, set the minutes in `.env` and start the stack again. `1440` is once a day,
and `0` turns automatic rescans off.

```sh
SCAN_INTERVAL_MINUTES=1440
```

### Time zone

Times are shown in the time zone that your browser reports. Some browsers report UTC for privacy, such as
Firefox with `privacy.resistFingerprinting`. If the times are off, set your
[time zone](https://en.wikipedia.org/wiki/List_of_tz_database_time_zones) in `.env` and start the stack
again. Every page and the logs then use it.

```sh
TZ=America/Los_Angeles
```

### On a server

- The dashboard listens on `127.0.0.1` only. **It has no login**, so anyone who can reach it can see
  your file names and change decisions. Set `BIND_ADDR=0.0.0.0` only on a network you trust, or put
  a reverse proxy with authentication in front.
- With rootless Podman, run `loginctl enable-linger $USER` so the containers keep running after you
  log out, and `systemctl --user enable podman-restart.service` to start them after a reboot.
- For NFS or SMB, set `STORAGE_PROFILE=network`. Keep the database volume on a local disk.
- For several libraries, mount their common parent and list the folders in `MEDIA_PATHS`, such as
  `/media/movies,/media/tv`.

### Back up and update

The database holds your decisions; everything else can be scanned again.

```sh
docker compose exec -T db pg_dump -U babelcue babelcue > babelcue.sql
docker compose pull && docker compose up -d     # the schema is updated at startup
```

With Podman, add `--force-recreate`. Without it, podman-compose downloads the new image but keeps the
old containers running:

```sh
podman-compose -f docker-compose.yml -f compose.podman.yml pull
podman-compose -f docker-compose.yml -f compose.podman.yml up -d --force-recreate
```

`POSTGRES_IMAGE=dhi.io/postgres:18-debian13` selects the hardened database image. Choose before the
first start: the two images store data differently, so switching later needs a dump and restore.

### Build it yourself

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

### Security scans

[Docker Scout](https://docs.docker.com/scout/) checks the `edge` image for known vulnerabilities after
every change and once a day. The badge at the top shows the result and
links to the list.

A scanner may report CVE-2025-47273 and CVE-2026-59890 for `setuptools` 70.3.0. Both are false alarms.
The [Docker Hardened Image for Python](https://hub.docker.com/hardened-images/catalog/dhi/python) that
Babelcue is built on includes `pip`, which bundles one module of that version, without the vulnerable
code. Docker's explanation for its image:

> pip vendors only a stripped pkg_resources tree derived from setuptools 70.3.0 and does not ship
> setuptools/package_index.py where this path-traversal flaw lives.

It is in Docker's [published statements for Python](https://github.com/docker-hardened-images/advisories/blob/ac44032aa9384ede490da954579d2a8033fb906d/vex/python/dhi-python.vex.json)
(search for `setuptools@70.3.0`). Docker Scout applies them to images built on Docker's when they are
[published with provenance and an SBOM](https://docs.docker.com/dhi/how-to/scan/#build-child-images-with-provenance-attestations),
as Babelcue's are.

## What the statuses mean

| Status | Meaning |
| --- | --- |
| Fixable | A text track looks forced (by its title, or under 15% of the largest track) but is not marked |
| Derivable | A full text track exists that a forced one could be made from |
| Missing | No subtitles in your language |
| Image only | Only PGS or VobSub subtitles, none marked as forced |
| Unknown | The audio language is not labelled |
| Error | The file could not be read |
| OK | The subtitle you need exists |
| Not applicable | You said that it needs none |

Good to know:

- Subtitle files next to a video count too if they share its name: `Movie (2010).en.forced.srt`.
  They need a language code. Files in subfolders such as `Subs/` are not looked at.
- Titles come from folder and file names. `Show/Season 01/Show S01E02.mkv` and `Movie (2010).mkv`
  work best; anything else is listed as "Unsorted", grouped by folder.
- A file is read again only when it or its sidecar files change. If a library folder is empty or
  unreadable, its files are kept, because that is what an unmounted share looks like.
- Trailers named like `Movie (2010)-trailer.mkv` are skipped. `IGNORE_PATTERNS` in `.env` changes which
  files and folders are. After you change it, press **Rescan**.
- The last part of a scan is "Counting subtitle lines". Most files say how many lines each
  subtitle track has. For files that do not, and have several tracks in one language, Babelcue counts them
  to find a track with far fewer lines than the others: probably the forced one. The index inside most MKV
  files gives the count in about a second. Files without a complete index are read completely, one at a time,
  after all others. That can take hours if there are many, but the results so far are already usable. **See the
  queue**, on the overview, lists the files that are left, what each still needs, and how fast the current
  one is being read. `COUNT_PACKETS_ENABLED=false` turns the counting off.
- While it reads whole files, Babelcue uses the time that other programs leave the disks free: most of it
  when they are quiet, very little when they are busy. The overview then says so. `GIVE_WAY=false` reads at
  full speed all the time instead, which can make other programs stutter.
- If the rest of a scan is too heavy, set `PROBE_CONCURRENCY=1`.
- Symbolic links to folders are not followed.
- With several filters on, the numbers beside the filter options can count a series whose matching
  properties belong to different episodes. The list itself is exact.

All settings are described in [.env.example](.env.example).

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
cd frontend && npm ci && npm run dev   # proxies /api to localhost:8080

# The whole stack, with either engine
scripts/smoke.sh docker compose -f docker-compose.yml -f compose.build.yml
scripts/smoke.sh podman-compose -f docker-compose.yml -f compose.build.yml -f compose.podman.yml
```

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
the text about it in this file and `.env.example`.

Put breaking changes first in the release notes, because the version number does not show them.
