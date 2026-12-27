# Install

You need Docker with Compose, or rootless Podman 4.4 or later with `podman-compose` 1.6 or later. The image
runs on amd64 and arm64.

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

Open <http://localhost:8080>. The first scan starts by itself, and you can use the results while it runs.

## Open it from other devices

At first, the dashboard only answers on the machine it runs on.

!!! warning "Babelcue has no login"

    Anyone who can reach the dashboard can see your file names and change your decisions. Never open it
    to the internet directly.

To open it to your home network, set this in `.env` and start the stack again:

```sh
BIND_ADDR=0.0.0.0
```

To use it from outside your home, put a reverse proxy with a login in front of it, or use a VPN.

## Portainer

Paste [`docker-compose.yml`](https://github.com/joe-eklund/babelcue/blob/master/docker-compose.yml) into a
new stack, and add the settings from `.env` as environment variables.

## Several libraries

`MEDIA_DIR` is one folder. If your movies and shows are in different places, use the folder that contains
both, and list the ones to scan as Babelcue sees them, below `/media`:

```sh
MEDIA_DIR=/srv
MEDIA_PATHS=/media/movies,/media/tv
```

You can then filter by library, and a library that is not mounted does not affect the others.

## Keep it running with Podman

Rootless containers stop when you log out, and do not start after a reboot, unless you run this once:

```sh
loginctl enable-linger $USER
systemctl --user enable podman-restart.service
```

## Which version you get

| Tag | Contents |
| --- | --- |
| `edge` | The newest code. The default, and the only tag until the first release |
| `latest` | The newest release |
| `2026.12.0` | One release, which never changes |

The images are on [Docker Hub](https://hub.docker.com/r/joeeklund/babelcue). To use another tag, set `BABELCUE_IMAGE` in `.env`, such as `docker.io/joeeklund/babelcue:latest`.
