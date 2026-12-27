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

New settings sometimes need a newer `docker-compose.yml`. If you have not changed yours, you can
[download it again](install.md#1-download-the-files). Keep your `.env`.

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

Keep a copy of `.env` too. It contains the password of the database, so store it safely.

## Restore

This is for a new, empty installation with the same or a newer version. Start only the database, load the
backup, then start the rest:

```sh
docker compose up -d --wait db
docker compose exec -T db psql -U babelcue babelcue < babelcue.sql
docker compose up -d
```
