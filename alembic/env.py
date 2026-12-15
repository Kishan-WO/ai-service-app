import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context

from ai_service.core.config import get_settings
from ai_service.db.base import Base
import ai_service.db.models # noqa: F401 (prevents linters from stripping unused model imports)

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata
target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    # url = config.get_main_option("sqlalchemy.url")
    url = get_settings().DATABASE_URL
    
    context.configure(
        url=url,
        target_metadata=target_metadata,
        compare_type=True,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


# Indexes that exist only in the migrations. An index on an expression is not declared in
# the models (the SQLite tests have no to_tsvector), so autogenerate must leave it alone.
INDEXES_ONLY_IN_MIGRATIONS = {"ix_chunks_text_search"}
# filled by PostgreSQL itself from the text; not in the model, SQLite has no tsvector
COLUMNS_ONLY_IN_MIGRATIONS = {"text_search"}
# LangGraph makes and upgrades these itself (agent_persistence.py)
LANGGRAPH_PREFIX = "checkpoint"


def include_object(item: object, name: str | None, type_: str, *_: object) -> bool:
    """Tell autogenerate which database objects to compare with the models."""
    if type_ in ("table", "index") and (name or "").startswith(LANGGRAPH_PREFIX):
        return False
    if type_ == "column" and name in COLUMNS_ONLY_IN_MIGRATIONS:
        return False
    return not (type_ == "index" and name in INDEXES_ONLY_IN_MIGRATIONS)


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        include_object=include_object,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    # Override sqlalchemy.url with the value from our validated settings (.env)
    config.set_main_option("sqlalchemy.url", get_settings().DATABASE_URL)

    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""

    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
