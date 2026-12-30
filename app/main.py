"""API entrypoint: python -m app.main. Serves /api, /healthz and the built frontend."""

import base64
import hashlib
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import DataError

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


# Pages load nothing from other sites, run no other scripts, and can't be shown inside another site.
CSP = (
    "default-src 'none'; script-src 'self'{hashes}; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; font-src 'self'; connect-src 'self'; manifest-src 'self'; "
    "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
)


def _policy(index: str) -> str:
    """Also allows the scripts written into the page itself."""
    scripts = [part.partition("</script>")[0] for part in index.split("<script>")[1:]]
    hashes = (base64.b64encode(hashlib.sha256(text.encode()).digest()).decode() for text in scripts)
    return CSP.format(hashes="".join(f" 'sha256-{h}'" for h in hashes))


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.wait_for_db()
    db.migrate()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="Babelcue", lifespan=lifespan)
    app.include_router(router)
    policy = _policy("")

    @app.middleware("http")
    async def protect(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        response.headers["Permissions-Policy"] = "camera=(), geolocation=(), microphone=()"
        # FastAPI's own pages about the API have scripts from another site.
        if request.url.path in ("/docs", "/redoc"):
            response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
        else:
            response.headers["Content-Security-Policy"] = policy
            response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
            response.headers["Cross-Origin-Embedder-Policy"] = "require-corp"
        return response

    @app.exception_handler(DataError)
    async def not_valid(_: Request, __: DataError):
        """A value that PostgreSQL can't hold, such as a far too large number."""
        return JSONResponse({"detail": "A value in this request is not valid."}, 422)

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
        policy = _policy(index)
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
