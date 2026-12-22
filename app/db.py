"""Engine, sessions, startup retry and migrations."""

import logging
import time
from functools import lru_cache
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

log = logging.getLogger(__name__)
MIGRATION_LOCK = 0xBABE1


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    return create_engine(
        settings.sqlalchemy_url,
        pool_size=settings.effective_probe_concurrency + 6,
        max_overflow=10,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 5},
    )


@lru_cache
def _factory() -> sessionmaker[Session]:
    return sessionmaker(get_engine(), expire_on_commit=False)


def session() -> Session:
    return _factory()()


def wait_for_db(timeout: float = 120) -> None:
    """Retry with backoff: compose start order is not something to rely on."""
    deadline = time.monotonic() + timeout
    delay = 0.5
    while True:
        try:
            with get_engine().connect() as conn:
                conn.execute(text("SELECT 1"))
            return
        except OperationalError as exc:
            if time.monotonic() + delay > deadline:
                raise
            log.warning("database not ready (%s); retrying in %.1fs", type(exc).__name__, delay)
            time.sleep(delay)
            delay = min(delay * 2, 10)


def _alembic_config() -> Config:
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    return config


def migrate() -> None:
    config = _alembic_config()
    with get_engine().connect() as conn:
        # Session-level lock, so two api containers cannot migrate at once.
        conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": MIGRATION_LOCK})
        conn.commit()
        try:
            config.attributes["connection"] = conn
            command.upgrade(config, "head")
            conn.commit()
        finally:
            conn.rollback()
            conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": MIGRATION_LOCK})
            conn.commit()


def schema_is_current() -> bool:
    head = ScriptDirectory.from_config(_alembic_config()).get_current_head()
    with get_engine().connect() as conn:
        return MigrationContext.configure(conn).get_current_revision() == head


def wait_for_schema(timeout: float = 300) -> None:
    """The api runs migrations; the worker waits here until they are done."""
    deadline = time.monotonic() + timeout
    while not schema_is_current():
        if time.monotonic() > deadline:
            raise RuntimeError("database schema is not current; is the api container running?")
        log.info("waiting for the api to apply migrations")
        time.sleep(2)
