# One image for api and worker. Works with BuildKit and Buildah.
# Base images are pinned by multi-arch digest (amd64 and arm64).
# Pulling from dhi.io needs a free Docker account: podman login dhi.io

FROM dhi.io/node:24-debian13-dev@sha256:c6bba161984656c70d0e436ac398f5edbcf950b7a23b6636bf99453bd28062be AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM ghcr.io/astral-sh/uv:0.9@sha256:538e0b39736e7feae937a65983e49d2ab75e1559d35041f9878b7b7e51de91e4 AS uv

FROM docker.io/mwader/static-ffmpeg:9.1-1@sha256:52d9dd0ea1d6521e6205634f27bb187860b1c5a4bb8f7f1279aded27184ae138 AS ffmpeg

FROM dhi.io/python:3.14-debian13-dev@sha256:2d7d46645faf564051fb39c5cdff3b190157895c284e49b6f3ebe9af031d36eb AS python
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-cache --compile-bytecode --python python3
COPY app/ app/
RUN python3 -m compileall -q app

# No shell and no package manager from here on: commands use the exec form.
FROM dhi.io/python:3.14-debian13@sha256:bf4416bd7ce36caca8adbcca7d0f1266e908da7d12f9418dd5048b2af7162833
WORKDIR /srv
ENV PATH=/srv/.venv/bin:/usr/local/bin:/usr/bin:/bin \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    STATIC_DIR=/srv/static
# Nothing installs packages at run time, and scanners flag the old code bundled in pip.
USER 0:0
RUN ["python3", "-c", "import glob, os, shutil; [shutil.rmtree(p) if os.path.isdir(p) else os.remove(p) for n in ('/usr/lib/python3/dist-packages/pip*', '/usr/lib/python3/dist-packages/setuptools*', '/usr/lib/python3/dist-packages/wheel*', '/usr/share/python-wheels', '/usr/bin/pip*') for p in glob.glob(n)]"]
USER 65532
COPY --from=ffmpeg /ffmpeg /ffprobe /usr/local/bin/
COPY --from=python /srv/.venv .venv
COPY --from=python /srv/app app
COPY --from=frontend /build/dist static
EXPOSE 8000
CMD ["python", "-m", "app.main"]
