"""progress events carry their numbers as JSON, for the frontend

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-21
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: Union[str, Sequence[str], None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("run_events", sa.Column("data", sa.JSON(), nullable=False,
                                          server_default="{}"))


def downgrade() -> None:
    with op.batch_alter_table("run_events") as batch:  # batch: SQLite can't drop a column in place
        batch.drop_column("data")
