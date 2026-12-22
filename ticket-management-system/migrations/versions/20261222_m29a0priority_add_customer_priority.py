"""Module 29: add a default priority to every customer (the expand step of an expand/contract change).

Tickets already have a priority. This column holds the priority a customer's new tickets should start at
(key accounts can start at high). It is nullable: the old version ignores it and keeps inserting customers
without it; the new version fills it. Later releases backfill the old rows, then (contract) make it NOT NULL
once every version writes it.

Revision ID: m29a0priority
Revises: a7d3c5e91b42
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "m29a0priority"
down_revision: Union[str, Sequence[str], None] = "a7d3c5e91b42"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Expand: a new, optional column. The old version ignores it; the new version fills it.
    op.add_column("customers", sa.Column("priority", sa.String(20), nullable=True))


def downgrade() -> None:
    op.drop_column("customers", "priority")
