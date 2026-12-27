---
icon: lucide/life-buoy
---

# Troubleshooting

Most answers are in the log of the worker, the part of Babelcue that reads your videos:

=== "Docker"

    ```sh
    docker compose logs worker
    ```

=== "Podman"

    ```sh
    podman-compose -f docker-compose.yml -f compose.podman.yml logs worker
    ```

## No files are found

The overview shows warnings from the last scan, and the log of the worker has more. Then check:

1. `MEDIA_DIR` is right. If you set `MEDIA_PATHS`, it lists the folders [as Babelcue sees
   them](install.md#several-libraries), such as `/media/movies`.
2. The user in `PUID` and `PGID` can read the videos and open the folders.

??? note "With Podman, if you can only read the videos through an extra group"

    Turn on `group_add` in `compose.podman.yml`.

## It says that no worker is running

Look at the log of the worker, as above.

!!! tip "Just updated?"

    The worker waits for the database at the start, so give it a minute.

## Counting subtitle lines takes very long

Look at **See the queue** on the overview. Files under "Read the whole file" are the slow ones, and Babelcue
[gives way](scans.md#giving-way-to-other-programs) while other programs use the disks. You can:

- use the results you already have,
- let it run overnight,
- or [turn the counting off](scans.md#3-count-subtitle-lines).

??? question "Why does a file have to be read completely?"

    Search the log of the worker for `no complete subtitle index`. The reason is in the same line.

## Scans slow down other programs

Read one file at a time:

```sh title=".env"
PROBE_CONCURRENCY=1
```

For videos on another machine, also set `STORAGE_PROFILE=network`.

## The times are wrong

Some browsers report the time zone UTC for privacy, such as Firefox with `privacy.resistFingerprinting`.
Set your time zone:

```sh title=".env"
TZ=America/Los_Angeles
```

## Something else

Search the issues, or open a new one.

[:fontawesome-brands-github: Issues on GitHub](https://github.com/joe-eklund/babelcue/issues){ .md-button }

!!! warning "Logs contain file names"

    Remove what you don't want to share.
