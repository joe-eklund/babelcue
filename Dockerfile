# One image for api and worker. Works with BuildKit and Buildah.
# Base images are pinned by multi-arch digest (amd64 and arm64).
# Pulling from dhi.io needs a free Docker account: podman login dhi.io

FROM dhi.io/node:24-debian13-dev@sha256:6177fa08a215a509f47d88df1d21aa1434226e7219f27ca0d584bbe7d94bf985 AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM ghcr.io/astral-sh/uv:0.14@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv

FROM docker.io/mwader/static-ffmpeg:9.1-1@sha256:52d9dd0ea1d6521e6205634f27bb187860b1c5a4bb8f7f1279aded27184ae138 AS ffmpeg

FROM dhi.io/python:3.14-debian13-dev@sha256:27a1f1e47c766df9118eb8b07c224f384be488b76d4cad80212f3401934c5ccc AS python
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-cache --compile-bytecode --python python3
COPY app/ app/
RUN python3 -m compileall -q app

# No shell and no package manager from here on: commands use the exec form.
FROM dhi.io/python:3.14-debian13@sha256:1032f0ddfda0929b0758c0fb2560295ea9776cf1e54d75c5f9102f0a1bdaf773
WORKDIR /srv
ENV PATH=/srv/.venv/bin:/usr/local/bin:/usr/bin:/bin \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    STATIC_DIR=/srv/static
COPY --from=ffmpeg /ffmpeg /ffprobe /usr/local/bin/
COPY --from=python /srv/.venv .venv
COPY --from=python /srv/app app
COPY --from=frontend /build/dist static
# Shown in the app. Empty when built from source.
ARG VERSION=""
ARG REVISION=""
ENV BABELCUE_VERSION=$VERSION BABELCUE_REVISION=$REVISION
EXPOSE 8000
CMD ["python", "-m", "app.main"]
