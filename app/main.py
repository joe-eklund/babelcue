"""API entrypoint: python -m app.main. Serves /api, /healthz and the built frontend."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app import db
from app.api.routes import router
from app.config import get_settings

# Set here because the minimal runtime image has no system MIME table.
MEDIA_TYPES = {
    ".webmanifest": "application/manifest+json",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".png": "image/png",
}

NO_TIME_ZONE = 'name="time-zone" content=""'  # in frontend/index.html


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.wait_for_db()
    db.migrate()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="Babelcue", lifespan=lifespan)
    app.include_router(router)

    @app.get("/healthz")
    def healthz():
        try:
            with db.session() as s:
                s.execute(text("SELECT 1"))
        except Exception:
            return JSONResponse({"status": "error", "database": "unreachable"}, 503)
        return {"status": "ok", "database": "ok"}

    static = Path(get_settings().static_dir)
    if (static / "index.html").is_file():
        index = (static / "index.html").read_text()
        app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

        # Icons and the manifest, which browsers expect at the root. Listed once at
        # startup, so a request can never name any other file.
        root_files = {p.name: p for p in static.iterdir() if p.is_file() and p.name != "index.html"}

        @app.get("/{path:path}", include_in_schema=False)
        def page(path: str):
            if path in root_files:
                file = root_files[path]
                return FileResponse(
                    file, media_type=MEDIA_TYPES.get(file.suffix),
                    headers={"Cache-Control": "public, max-age=3600"},
                )
            if path == "api" or path.startswith("api/"):
                raise HTTPException(404)
            # Every other path is a client-side route.
            # The time zone is part of the page, so that no time is ever shown in another one.
            html = index.replace(NO_TIME_ZONE, f'name="time-zone" content="{get_settings().tz}"')
            return HTMLResponse(html, headers={"Cache-Control": "no-cache"})

    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    uvicorn.run(create_app(), host="0.0.0.0", port=8000, access_log=False)
