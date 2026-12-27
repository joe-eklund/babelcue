---
icon: lucide/download
---

# Install

!!! info "What you need"

    - Docker with Compose, or rootless Podman 4.4 or later with `podman-compose` 1.6 or later
    - A machine with amd64 or arm64

## 1. Download the files

```sh
mkdir babelcue && cd babelcue
from=https://raw.githubusercontent.com/joe-eklund/babelcue/master
curl -fsSL -O $from/docker-compose.yml -O $from/compose.podman.yml -o .env $from/.env.example
```

## 2. Fill in the settings

Open `.env` and set these four. All others are optional: see [Settings](settings.md).

| Setting | Value |
| --- | --- |
| `POSTGRES_PASSWORD` | A new password for the database. Letters and digits only |
| `MEDIA_DIR` | The folder with your videos, such as `/srv/media` |
| `PUID` | Your user number: what `id -u` prints |
| `PGID` | Your group number: what `id -g` prints |

That user needs permission to read the videos.

!!! tip "Not English?"

    If you need subtitles in another language than English, set `MY_LANGUAGES` too.

## 3. Start it

=== "Docker"

    ```sh
    docker compose up -d
    ```

=== "Podman"

    ```sh
    podman-compose -f docker-compose.yml -f compose.podman.yml up -d
    ```

!!! success "Open <http://localhost:8080>"

    The first scan starts by itself, and you can use the results while it runs.

<div class="grid cards" markdown>

-   :lucide-radar: **[How scans work](scans.md)**

    ---

    What Babelcue does while you wait

-   :lucide-list-checks: **[Results and statuses](results.md)**

    ---

    What the list tells you, and what helps

</div>

## Open it from other devices

At first, the dashboard only answers on the machine it runs on.

!!! warning "Babelcue has no login"

    Anyone who can reach the dashboard can see your file names and change your decisions. Never open it
    to the internet directly.

To open it to your home network, set this in `.env` and start the stack again:

```sh title=".env"
BIND_ADDR=0.0.0.0
```

To use it from outside your home, put a reverse proxy with a login in front of it, or use a VPN.

## Portainer

Paste [`docker-compose.yml`](https://github.com/joe-eklund/babelcue/blob/master/docker-compose.yml) into a
new stack, and add the settings from `.env` as environment variables.

## Several libraries

### Below one folder

Say your videos are in `/srv/movies` and `/srv/tv`. Set `MEDIA_DIR` to the folder that contains both, and
list the ones to scan as Babelcue sees them, below `/media`:

```sh title=".env"
MEDIA_DIR=/srv
MEDIA_PATHS=/media/movies,/media/tv
```

### In different places

Say your movies are in `/mnt/pool/Video/Movies` and your shows in `/home/me/tv`. `MEDIA_DIR` is the first
folder, which Babelcue sees as `/media`. Give the second one a name of its own, here `/tv`:

```sh title=".env"
MEDIA_DIR=/mnt/pool/Video/Movies
MEDIA_PATHS=/media,/tv
```

Then connect that name to the folder:

=== "Docker"

    Create this file next to `docker-compose.yml`. Docker reads it by itself.

    ```yaml title="docker-compose.override.yml"
    services:
      worker:
        volumes:
          - /home/me/tv:/tv:ro
    ```

=== "Podman"

    Add the last two lines below `worker:` in this file:

    ```yaml title="compose.podman.yml"
      worker:
        userns_mode: keep-id
        security_opt:
          - label=disable
        volumes:
          - /home/me/tv:/tv:ro
    ```

=== "Portainer"

    Add the last line to `worker:` in the stack:

    ```yaml
        volumes:
          - ${MEDIA_DIR:?set it in .env}:/media:ro
          - /home/me/tv:/tv:ro
    ```

Start the stack again. For more folders, add a line and a name for each. `:ro` means read-only, so Babelcue
can't change your videos.

!!! warning "Not below `/media`"

    Use a name such as `/tv`, not `/media/tv`. `/media` is read-only, so nothing can be added inside it.

### What you get

You can filter by library, and a library that is not mounted does not affect the others.

## Keep it running with Podman

Rootless containers stop when you log out, and do not start after a reboot, unless you run this once:

```sh
loginctl enable-linger $USER
systemctl --user enable podman-restart.service
```

## Which version you get

| Tag | Contents |
| --- | --- |
| `edge` | :lucide-flask-conical: The newest code. The default, and the only tag until the first release |
| `latest` | :lucide-package-check: The newest release |
| `2026.12.0` | :lucide-pin: One release, which never changes |

The images are on [Docker Hub](https://hub.docker.com/r/joeeklund/babelcue). To use another
tag, set:

```sh title=".env"
BABELCUE_IMAGE=docker.io/joeeklund/babelcue:latest
```
