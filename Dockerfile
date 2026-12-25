# One image for api and worker. Works with BuildKit and Buildah.
# Base images are pinned by multi-arch digest (amd64 and arm64).
# Pulling from dhi.io needs a free Docker account: podman login dhi.io

FROM dhi.io/node:24-debian13-dev@sha256:86653876ce08bb6f8eddffe49e7aff005d9802c04b2f2b0474abf3ee7d1e97c8 AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM ghcr.io/astral-sh/uv:0.9@sha256:538e0b39736e7feae937a65983e49d2ab75e1559d35041f9878b7b7e51de91e4 AS uv

FROM docker.io/mwader/static-ffmpeg:8.0@sha256:415a41fa3167b890b9703d20bd0f00bf1e9dab8a4b6c27fef1445b2bf5f1ab4a AS ffmpeg

FROM dhi.io/python:3.14-debian13-dev@sha256:a01cac474f8cdba56e133a214029c56f764311d920bf8b8770b8d550e1010c8a AS python
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-cache --compile-bytecode --python python3
COPY app/ app/
RUN python3 -m compileall -q app

# No shell and no package manager from here on: commands use the exec form.
FROM dhi.io/python:3.14-debian13@sha256:619226f2c67077ed3c3eb7d1b99bb1eca74e6f21d7c9fc038c783b52c3b76c9d
WORKDIR /srv
ENV PATH=/srv/.venv/bin:/usr/local/bin:/usr/bin:/bin \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    STATIC_DIR=/srv/static
COPY --from=ffmpeg /ffmpeg /ffprobe /usr/local/bin/
COPY --from=python /srv/.venv .venv
COPY --from=python /srv/app app
COPY --from=frontend /build/dist static
EXPOSE 8000
CMD ["python", "-m", "app.main"]
