"""The Alembic migrations build exactly the tables the code defines, and can be undone."""
from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine

from backend.api.store import metadata, ours, sqlalchemy_url

ROOT = Path(__file__).resolve().parent.parent


def migrate(url: str, target: str = "head") -> None:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, target) if target == "head" else command.downgrade(cfg, target)


def schema_diff(url: str) -> list:
    engine = create_engine(sqlalchemy_url(url))
    with engine.connect() as c:
        diff = compare_metadata(MigrationContext.configure(c, opts={"include_name": ours}), metadata)
    engine.dispose()
    return diff


def test_migrations_match_the_code_and_downgrade(tmp_path):
    url = f"sqlite:///{tmp_path / 'm.db'}"
    migrate(url)
    assert schema_diff(url) == []
    migrate(url, "base")
    tables = {d[1].name for d in schema_diff(url) if d[0] == "add_table"}
    assert tables == {"runs", "run_events", "daily_usage"}  # all gone again
