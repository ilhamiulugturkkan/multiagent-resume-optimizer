"""Create or update every table: ours (Alembic) and LangGraph's checkpoint tables.

Runs as its own step before the app starts (`python -m backend.api.migrate`), as the user
that owns the tables. With APP_DB_USER and APP_DB_PASSWORD set it also creates the user the
app connects as, which can read and write rows but not create, change or drop tables.
"""
import logging
import os
from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import sql

from backend.api.logs import configure_logging

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"
# What the app reads and writes. Not the migration history tables.
APP_TABLES = ("runs", "run_events", "daily_usage",
              "checkpoints", "checkpoint_blobs", "checkpoint_writes")
logger = logging.getLogger(__name__)


def migrate(database_url: str) -> None:
    config = Config(ALEMBIC_INI)
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))  # ini escaping
    command.upgrade(config, "head")
    with PostgresSaver.from_conn_string(database_url) as saver:
        saver.setup()


def grant_app_access(database_url: str, user: str, password: str) -> None:
    """Create the app's user, or update its password, with rights to APP_TABLES' rows only."""
    role = sql.Identifier(user)
    with psycopg.connect(database_url) as c:  # one transaction: all of it or nothing
        if c.execute("SELECT current_user").fetchone()[0] == user:
            raise ValueError("APP_DB_USER must not be the user that owns the tables")
        # hashed here, so the password itself never reaches the server's logs
        hashed = c.pgconn.encrypt_password(password.encode(), user.encode(), b"scram-sha-256").decode()
        exists = c.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (user,)).fetchone()
        c.execute(sql.SQL("{} ROLE {} LOGIN PASSWORD {}").format(
            sql.SQL("ALTER" if exists else "CREATE"), role, sql.Literal(hashed)))
        c.execute(sql.SQL("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {}").format(role))
        c.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(role))
        c.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE ON {} TO {}").format(
            sql.SQL(", ").join(sql.Identifier("public", t) for t in APP_TABLES), role))


if __name__ == "__main__":
    configure_logging()
    migrate(os.environ["DATABASE_URL"])
    app_user, app_password = os.environ.get("APP_DB_USER"), os.environ.get("APP_DB_PASSWORD")
    if bool(app_user) != bool(app_password):
        raise SystemExit("Set both APP_DB_USER and APP_DB_PASSWORD, or neither.")
    if app_user:
        grant_app_access(os.environ["DATABASE_URL"], app_user, app_password)
    logger.info("database is up to date")
