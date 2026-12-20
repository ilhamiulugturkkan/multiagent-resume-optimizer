"""Create or update every table: ours (Alembic) and LangGraph's checkpoint tables.

Runs as its own step before the app starts (`python -m backend.api.migrate`), so the
app's database user needs no right to create or change tables.
"""
import logging
import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from langgraph.checkpoint.postgres import PostgresSaver

from backend.api.logs import configure_logging

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"
logger = logging.getLogger(__name__)


def migrate(database_url: str) -> None:
    config = Config(ALEMBIC_INI)
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))  # ini escaping
    command.upgrade(config, "head")
    with PostgresSaver.from_conn_string(database_url) as saver:
        saver.setup()


if __name__ == "__main__":
    configure_logging()
    migrate(os.environ["DATABASE_URL"])
    logger.info("database is up to date")
