---
icon: lucide/server-cog
---

# Run your own index

Your own [Babelcue Index](babelcue-and-index.md) has the same website and API as the community's, and you alone
decide what is in it. You don't need Babelcue for it.

!!! info "What you need"

    - A server with amd64 or arm64, and Docker with Compose. 1 GB of memory is enough
    - A name that points to the server, such as `index.example.com`
    - Ports 80 and 443 open, unless you [use your own reverse proxy](#behind-your-own-reverse-proxy)

    You sign in with a passkey. Those only work with HTTPS and a name, not with an IP address.

## 1. Download the files

```sh
mkdir babelcue-index && cd babelcue-index
from=https://raw.githubusercontent.com/joe-eklund/babelcue-index/main
curl -fsSL --create-dirs -o compose.yml $from/compose.yml -o deploy/Caddyfile $from/deploy/Caddyfile -o .env $from/.env.example
```

## 2. Fill in the settings

Open `.env` and set these three:

| Setting | Value |
| --- | --- |
| `SITE_URL` | The address of your index, such as `https://index.example.com` |
| `POSTGRES_PASSWORD` | A new password for the database. Letters and digits only |
| `CONTACT` | How people reach you: an email address, or a link to a contact page. **Everyone can see it** on the website |

These are optional:

| Setting | What it does |
| --- | --- |
| `ALLOW_SEARCH_ENGINES` | `true` lets search engines list your index. `false` asks them not to |
| `FIND_NUMBERS` | `true` looks up IMDb and TMDB numbers at Wikidata. It sends the titles and your `CONTACT` there |
| `SOURCE_LINK` | Where the **Source code** link at the bottom of every page goes. Only needed if [you change the code](#good-to-know) |
| `SHOW_BACKUPS` | `true` shows on the admin page when the [nightly backup](#back-up) last worked |

## 3. Start it

```sh
docker compose up -d
```

[Caddy](https://caddyserver.com) gets the HTTPS certificate by itself. That can take a minute.

## 4. Sign in

This prints a link for adding your passkey. It works once, for a short time:

```sh
docker compose exec app python -m app.cli setup-link
```

!!! success "Your index is online"

    It is still empty. Next: [fill and manage it](manage-your-index.md).

Anyone who knows the address can read your index. Only you can change it.

## Behind your own reverse proxy

If you already have a proxy that takes care of HTTPS, leave out Caddy. Create this file next to `compose.yml`:

```yaml title="compose.override.yml"
services:
  app:
    ports:
      - "127.0.0.1:8090:8000"
```

Start only the website, which starts its database too, and point your proxy at port 8090:

```sh
docker compose up -d app
```

`SITE_URL` is still the address that people open. The proxy has to pass on each visitor's address in
`X-Forwarded-For`, because the limits for requests count by address.

## Update

```sh
docker compose pull
docker compose up -d # (1)!
```

1. Behind your own reverse proxy: `docker compose up -d app`

## Back up

This saves everything but the sign-ins:

```sh
docker compose exec -T db pg_dump -U index -Fc --exclude-table-data=token index > index.dump
```

Keep a copy of `.env` too, and store both safely. The admin page only knows about
[the nightly backups to Backblaze](https://github.com/joe-eklund/babelcue-index/tree/main/deploy) that
index.babelcue.com uses. If you set those up as well, set `SHOW_BACKUPS=true`.

## Restore

This replaces everything in the index:

```sh
docker compose stop app
docker compose exec -T db pg_restore -U index -d index --clean --if-exists --single-transaction --no-owner < index.dump
docker compose start app
```

## Good to know

- **Privacy:** the Privacy page says what the software stores. You run the website, so check that it is right for
  your server too, for example if your proxy keeps a log of visits. You can
  [add your own text](manage-your-index.md#say-whose-index-it-is) to it.
- **Your own changes:** the code is under the
  [AGPL-3.0](https://github.com/joe-eklund/babelcue-index/blob/main/LICENSE). If you change it and let others use
  the website, offer them your version of the code: put a link to it in `SOURCE_LINK`.
