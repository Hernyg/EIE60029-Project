from alembic import context
from sqlalchemy import create_engine, pool, text

from app.settings import Settings
from app.store import metadata

settings = Settings()
engine = create_engine(
    settings.migration_database_url or settings.database_url,
    poolclass=pool.NullPool,
    connect_args={"options": "-c search_path=public"},
)
with engine.connect() as connection:
    connection.execute(text("CREATE SCHEMA IF NOT EXISTS m2"))
    connection.commit()
    context.configure(
        connection=connection,
        version_table_schema="m2",
        target_metadata=metadata,
        include_schemas=True,
        include_name=lambda name, kind, parents: name == "m2" if kind == "schema" else True,
    )
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
