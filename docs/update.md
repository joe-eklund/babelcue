---
icon: lucide/refresh-cw
---

# Update and back up

## Update

=== "Docker"

    ```sh
    docker compose pull
    docker compose up -d
    ```

=== "Podman"

    ```sh
    podman-compose -f docker-compose.yml -f compose.podman.yml pull
    podman-compose -f docker-compose.yml -f compose.podman.yml up -d --force-recreate
    ```

=== "Portainer"

    Open the stack and choose **Update the stack**, with **Re-pull image** turned on.

The database is updated by itself at the start. Files that were already read are not read again. If a whole
file was being read, that one starts over.

!!! tip "To use new settings"

    They sometimes need a newer `docker-compose.yml`. This replaces only that file, so your `.env` stays. If
    you changed yours, make the same change again afterwards.

    ```sh
    curl -fsSL -O https://raw.githubusercontent.com/joe-eklund/babelcue/master/docker-compose.yml
    ```

## Back up

The database holds your decisions, such as dismissed files. Everything else can be scanned again.

=== "Docker"

    ```sh
    docker compose exec -T db pg_dump -U babelcue babelcue > babelcue.sql
    ```

=== "Podman"

    ```sh
    podman-compose -f docker-compose.yml -f compose.podman.yml exec -T db pg_dump -U babelcue babelcue > babelcue.sql
    ```

!!! warning "Keep a copy of `.env` too"

    It contains the password of the database, so store it safely.

## Restore

!!! info "For a new, empty installation"

    It needs the same version as the backup, or a newer one.

```sh
docker compose up -d --wait db # (1)!
docker compose exec -T db psql -U babelcue babelcue < babelcue.sql # (2)!
docker compose up -d # (3)!
```

1. Start only the database.
2. Load the backup.
3. Start the rest.
