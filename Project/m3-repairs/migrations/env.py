from alembic import context
from sqlalchemy import create_engine, pool, text

from app.settings import Settings

settings = Settings()
url = context.config.attributes.get("database_url") or settings.migration_url
engine = create_engine(url, poolclass=pool.NullPool)
with engine.connect() as connection:
    connection.execute(text("CREATE SCHEMA IF NOT EXISTS m3"))
    connection.commit()
    context.configure(connection=connection, version_table_schema="m3")
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
