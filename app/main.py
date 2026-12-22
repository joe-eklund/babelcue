"""API entrypoint: python -m app.main. Serves /api, /healthz and the built frontend."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app import db
from app.api.routes import router
from app.config import get_settings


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
        app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def page(path: str):
            if path == "api" or path.startswith("api/"):
                raise HTTPException(404)
            # Every other path is a client-side route.
            return FileResponse(static / "index.html", headers={"Cache-Control": "no-cache"})

    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    uvicorn.run(create_app(), host="0.0.0.0", port=8000, access_log=False)
