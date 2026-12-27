# Problems and answers

## No files are found

- Check that `MEDIA_DIR` is right, and that `MEDIA_PATHS`, if you set it, starts with `/media`.
- Check that the user in `PUID` and `PGID` can read the videos and open the folders.
- The overview shows warnings from the last scan. The log of the worker has more:

=== "Docker"

    ```sh
    docker compose logs worker
    ```

=== "Podman"

    ```sh
    podman-compose -f docker-compose.yml -f compose.podman.yml logs worker
    ```

With Podman, if you can only read the videos through an extra group, turn on `group_add` in
`compose.podman.yml`.

## It says that no worker is running

The worker is the part that reads your videos. Look at its log, as above. It waits for the database at
the start, so give it a minute after an update.

## Counting subtitle lines takes very long

Look at **See the queue** on the overview. Files under "Read the whole file" are the slow ones, and Babelcue
[gives way](scans.md#giving-way-to-other-programs) while other programs use the disks. You can already use
the results, let it run overnight, or turn the counting off.

To see why a file has to be read completely, search the log of the worker for
`no complete subtitle index`.

## Scans slow down other programs

Set `PROBE_CONCURRENCY=1`. For videos on another machine, also set `STORAGE_PROFILE=network`.

## The times are wrong

Some browsers report the time zone UTC for privacy, such as Firefox with `privacy.resistFingerprinting`.
Set your time zone in `.env`, such as `TZ=America/Los_Angeles`.

## Something else

Search the [issues on GitHub](https://github.com/joe-eklund/babelcue/issues), or open a new one. Logs contain
file names, so remove what you don't want to share.
