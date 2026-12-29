"""Alembic environment for async SQLAlchemy. The database URL comes from app settings (.env)."""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection

from app.core import storage as storage_models  # noqa: F401  (media_files)
from app.core.config import get_settings
from app.core.db import Base, make_engine
from app.core.dburl import parse_database_url
from app.modules.booking import models as booking_models  # noqa: F401
from app.modules.dashboard import models as dashboard_models  # noqa: F401

# Import each module's models here as they are added, so autogenerate can see them.
from app.modules.events import models as events_models  # noqa: F401
from app.modules.identity import models as identity_models  # noqa: F401
from app.modules.notify import models as notify_models  # noqa: F401
from app.modules.payments import models as payments_models  # noqa: F401
from app.modules.tickets import models as tickets_models  # noqa: F401

config = context.config
# Not put into alembic.ini's options: the URL holds the password, and configparser would
# choke on a % in it. Migrations use the direct (not pooled) Neon address (D-085).
DATABASE_URL = get_settings().database_url

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Emit SQL to stdout without connecting to a database."""
    context.configure(
        url=parse_database_url(DATABASE_URL).url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = make_engine(DATABASE_URL, poolclass=pool.NullPool)
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_async_migrations())
