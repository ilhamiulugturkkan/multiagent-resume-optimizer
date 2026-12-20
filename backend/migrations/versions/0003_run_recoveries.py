"""count how many restarts each run was resumed after

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-20
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, Sequence[str], None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("recoveries", sa.Integer(), nullable=False,
                                    server_default="0"))


def downgrade() -> None:
    with op.batch_alter_table("runs") as batch:  # batch: SQLite can't drop a column in place
        batch.drop_column("recoveries")
