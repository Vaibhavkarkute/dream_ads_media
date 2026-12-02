import os
from logging.config import fileConfig
from sqlalchemy import engine_from_config, pool
from alembic import context

config = context.config

if config.config_file_name is not None:
    try:
        fileConfig(config.config_file_name)
    except Exception:
        pass

# Override sqlalchemy.url with DATABASE_URL environment variable when running in Docker
db_url = os.environ.get("DATABASE_URL")
if db_url:
    # Alembic's ConfigParser treats percent signs as interpolation markers.
    # Escaping lets encoded credentials (for example `%40`) pass through intact.
    config.set_main_option("sqlalchemy.url", db_url.replace("%", "%%"))

try:
    from app.models.entities import Base
    target_metadata = Base.metadata
except Exception:
    target_metadata = None


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def _run_with_connection(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # A caller may pass an open connection (Alembic's shared-connection recipe), e.g. the
    # agent orchestrator migrating an in-memory SQLite database without touching the disk.
    shared = config.attributes.get("connection")
    if shared is not None:
        _run_with_connection(shared)
        return
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        _run_with_connection(connection)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
