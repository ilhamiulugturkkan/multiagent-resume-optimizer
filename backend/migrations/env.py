"""Alembic entry point: applies backend/migrations/versions to DATABASE_URL."""
import os

from alembic import context
from sqlalchemy import create_engine

from backend.api.store import metadata, ours, sqlalchemy_url

# a URL set in code (tests) wins over the environment
url = context.config.get_main_option("sqlalchemy.url") or os.environ["DATABASE_URL"]
with create_engine(sqlalchemy_url(url)).connect() as connection:
    context.configure(connection=connection, target_metadata=metadata, include_name=ours)
    with context.begin_transaction():
        context.run_migrations()
