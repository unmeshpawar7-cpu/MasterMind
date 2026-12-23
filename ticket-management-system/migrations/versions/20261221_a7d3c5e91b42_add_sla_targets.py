"""add sla_targets: hours to resolve a ticket of each priority (dashboard SLA tracking)

Revision ID: a7d3c5e91b42
Revises: b428731d9aa1
Create Date: 2026-12-21 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a7d3c5e91b42'
down_revision: Union[str, Sequence[str], None] = 'b428731d9aa1'  # after main's assistant_actions (merge)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DEFAULTS = {"critical": 4.0, "high": 8.0, "medium": 24.0, "low": 72.0}


def upgrade() -> None:
    """Upgrade schema."""
    table = op.create_table('sla_targets',
    sa.Column('priority', sa.String(length=10), nullable=False),
    sa.Column('target_hours', sa.Numeric(precision=6, scale=1, asdecimal=False), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.CheckConstraint("priority IN ('low', 'medium', 'high', 'critical')", name=op.f('ck_sla_targets_priority_allowed')),
    sa.CheckConstraint('target_hours > 0 AND target_hours <= 8760', name=op.f('ck_sla_targets_target_hours_range')),
    sa.PrimaryKeyConstraint('priority', name=op.f('pk_sla_targets'))
    )
    op.bulk_insert(table, [{"priority": p, "target_hours": h} for p, h in DEFAULTS.items()])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('sla_targets')
