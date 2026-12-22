"""each run keeps the tokens it used and what they cost

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-21
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: Union[str, Sequence[str], None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("runs", sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("runs", sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"))


def downgrade() -> None:
    with op.batch_alter_table("runs") as batch:  # batch: SQLite can't drop a column in place
        batch.drop_column("cost_usd")
        batch.drop_column("output_tokens")
        batch.drop_column("input_tokens")
