from alembic import context
from sqlalchemy import create_engine

from app.config import get_settings
from app.models import Base


def run(connection):
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


existing = context.config.attributes.get("connection")
if existing is not None:
    run(existing)
else:  # the alembic command line
    with create_engine(get_settings().sqlalchemy_url).connect() as conn:
        run(conn)
        conn.commit()
