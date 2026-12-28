"""Integration tests need PostgreSQL (TEST_DATABASE_URL); each xdist worker gets
its own database. Media fixtures are generated with ffmpeg, never committed."""

import os

import psycopg
import pytest
from sqlalchemy import text

from app import db
from app.config import Settings, get_settings
from app.probe import pressure
from app.worker import Worker
from tests.media import Library

SERVER = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://postgres:test@localhost:55432/postgres"
)


@pytest.fixture(scope="session")
def database():
    name = f"babelcue_test_{os.environ.get('PYTEST_XDIST_WORKER', 'main')}"
    with psycopg.connect(SERVER, autocommit=True, connect_timeout=5) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
        conn.execute(f"CREATE DATABASE {name}")
    os.environ["DATABASE_URL"] = SERVER.rsplit("/", 1)[0] + f"/{name}"
    get_settings.cache_clear()
    db.get_engine.cache_clear()
    db._factory.cache_clear()
    db.migrate()
    yield
    db.get_engine().dispose()


@pytest.fixture
def s(database):
    with db.session() as session:
        session.execute(text(
            "TRUNCATE title, media_file, job, scan_run, worker_heartbeat, override, "
            "scan_pause, scan_change "
            "RESTART IDENTITY CASCADE"
        ))
        session.commit()
        yield session


@pytest.fixture(autouse=True)
def short_blind_rest(monkeypatch):
    """Only Linux tells how busy the disks are; elsewhere each count would take seconds."""
    monkeypatch.setattr(pressure, "BLIND_REST", 0.01)


@pytest.fixture
def library(tmp_path):
    root = tmp_path / "media"
    root.mkdir()
    return Library(root)


@pytest.fixture
def make_worker(s, library):
    def make(**overrides) -> Worker:
        values = {"media_paths": str(library.root), "job_lease_seconds": 5,
                  "scan_interval_minutes": 0} | overrides
        return Worker(Settings(**values))

    return make


@pytest.fixture
def client(s):
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app()) as client:
        yield client
