---
icon: lucide/settings
---

# Settings

Settings are in the file `.env`, next to `docker-compose.yml`. After a change, start the stack again:

=== "Docker"

    ```sh
    docker compose up -d
    ```

=== "Podman"

    ```sh
    podman-compose -f docker-compose.yml -f compose.podman.yml up -d --force-recreate
    ```

The **Settings** page in Babelcue shows the values in effect. You can't change them there.

??? tip "A setting has no effect?"

    Your `docker-compose.yml` may be older than the setting.
    [Download it again](install.md#1-download-the-files), but keep your `.env`.

## Required

| Setting | Meaning |
| --- | --- |
| `POSTGRES_PASSWORD` | The password of the database. Letters and digits only |
| `MEDIA_DIR` | The folder with your videos. Babelcue sees it as `/media` and can't write to it |
| `PUID`, `PGID` | The user and group that read your videos. Without them, `1000` |

!!! warning "Choose the password before the first start"

    The database keeps the one from its first start.

## Your library

| Setting | Default | Meaning |
| --- | --- | --- |
| `MY_LANGUAGES` | `en` | The languages you understand, such as `en,fr`. See [which subtitle you need](results.md#which-subtitle-you-need) |
| `PREFER_ORIGINAL_AUDIO` | `false` | Set `true` if you [don't watch dubs](results.md#if-you-prefer-the-original-audio) |
| `MEDIA_PATHS` | `/media` | The folders to scan, as Babelcue sees them, separated by commas. See [several libraries](install.md#several-libraries) |
| `VIDEO_EXTENSIONS` | `mkv,mp4,m4v,mov,avi,` `webm,ts,m2ts,wmv,mpg,mpeg` | The kinds of files to look at |
| `IGNORE_PATTERNS` | `*-trailer.*` | Files and folders to skip, by name. `*` stands for anything. Your list replaces the default. Press **Rescan** after a change |

## Scans

| Setting | Default | Meaning |
| --- | --- | --- |
| `SCAN_INTERVAL_MINUTES` | `360` | Time from the end of one scan to the next. `1440` is once a day, `0` only when you press **Rescan** |
| `STORAGE_PROFILE` | `local` | Use `network` for NFS and SMB shares: it reads fewer files at once, waits longer and tries again after errors |
| `PROBE_CONCURRENCY` | 4, or 2 with `network` | How many files are read at once. Set `1` if a scan is too heavy |
| `PROBE_TIMEOUT_SECONDS` | 60, or 180 with `network` | How long reading the tracks of one file may take |
| `COUNT_PACKETS_ENABLED` | `true` | Whether to [count subtitle lines](scans.md#3-count-subtitle-lines) if a file does not say how many it has |
| `GIVE_WAY` | `true` | Whether to [leave the disks to other programs](scans.md#giving-way-to-other-programs) while reading whole files |

## The dashboard

| Setting | Default | Meaning |
| --- | --- | --- |
| `BIND_ADDR` | `127.0.0.1` | Where the dashboard listens. `0.0.0.0` opens it to your network. [There is no login](install.md#open-it-from-other-devices) |
| `PORT` | `8080` | The port of the dashboard |
| `TZ` | Your browser's | The [time zone](https://en.wikipedia.org/wiki/List_of_tz_database_time_zones), such as `America/Los_Angeles` |

## When a track looks forced

Babelcue compares tracks in the same language. One that is much smaller than the largest is probably forced.

| Setting | Default | Meaning |
| --- | --- | --- |
| `FORCED_MAX_RATIO` | `0.15` | A track looks forced below this share of the largest one. `0.15` is 15% |
| `FORCED_MIN_FRAMES` | `3` | A track with fewer lines than this is ignored |
| `FORCED_MIN_BYTES` | `100` | The same in bytes, for files that only say how large a track is |

!!! success "No new scan needed"

    After a change to these, `MY_LANGUAGES` or `PREFER_ORIGINAL_AUDIO`, the results are updated without
    reading the files again.

## Image and database

| Setting | Default | Meaning |
| --- | --- | --- |
| `BABELCUE_IMAGE` | `docker.io/joeeklund/babelcue:edge` | The [version](install.md#which-version-you-get) to run |
| `POSTGRES_IMAGE` | `docker.io/library/postgres:18` | `dhi.io/postgres:18-debian13` is the hardened one |
| `DATABASE_URL` | The included database | Another PostgreSQL server, such as `postgresql://user:password@host:5432/babelcue` |

!!! warning "Choose the database image before the first start"

    The normal and the hardened one store data differently.
