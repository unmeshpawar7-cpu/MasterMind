"""add ticket management columns, five statuses and priorities

Revision ID: 32459e2c7dac
Revises: c66c1184606f
Create Date: 2026-12-18 09:10:00.000000

Ticket management, step 2 (expand). Every new column is optional or filled by the database, so the
course loader, the pipeline and API v1 keep working. The status rule is widened from three values to
five; CHECK rules are invisible to autogenerate, so this part is written by hand.

SQLite cannot add a column whose default is CURRENT_TIMESTAMP, or change a CHECK rule, in place:
SQLite rebuilds the table (batch mode, recreate="always"); PostgreSQL runs plain ALTER TABLE statements.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '32459e2c7dac'
down_revision: Union[str, Sequence[str], None] = 'c66c1184606f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_STATUSES = "status IN ('new', 'in_progress', 'resolved')"
NEW_STATUSES = "status IN ('new', 'in_progress', 'pending', 'resolved', 'closed')"
PRIORITIES = "priority IN ('low', 'medium', 'high', 'critical')"


def recreate_mode() -> str:
    """SQLite cannot change constraints in place, so the table is rebuilt; PostgreSQL alters it directly."""
    return "always" if op.get_context().dialect.name == "sqlite" else "auto"


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('tickets', schema=None, recreate=recreate_mode()) as batch_op:
        batch_op.add_column(sa.Column('title', sa.String(length=200), nullable=True))
        batch_op.add_column(sa.Column('description', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('priority', sa.String(length=20), server_default='medium', nullable=False))
        batch_op.add_column(sa.Column('category_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('reporter_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('assignee_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
        batch_op.add_column(sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
        batch_op.create_foreign_key(batch_op.f('fk_tickets_category_id'), 'categories', ['category_id'], ['category_id'])
        batch_op.create_foreign_key(batch_op.f('fk_tickets_reporter_id'), 'users', ['reporter_id'], ['user_id'])
        batch_op.create_foreign_key(batch_op.f('fk_tickets_assignee_id'), 'users', ['assignee_id'], ['user_id'])
        batch_op.drop_constraint(batch_op.f('ck_tickets_status_allowed'), type_='check')
        batch_op.create_check_constraint(batch_op.f('ck_tickets_status_allowed'), NEW_STATUSES)
        batch_op.create_check_constraint(batch_op.f('ck_tickets_priority_allowed'), PRIORITIES)
        batch_op.create_index('ix_tickets_assignee_id', ['assignee_id'], unique=False)
        batch_op.create_index('ix_tickets_reporter_id', ['reporter_id'], unique=False)
        batch_op.create_index('ix_tickets_priority', ['priority'], unique=False)
        batch_op.create_index('ix_tickets_category_id', ['category_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema: fold the two new statuses into the nearest old one, then contract."""
    op.execute("UPDATE tickets SET status = 'in_progress' WHERE status = 'pending'")
    op.execute("UPDATE tickets SET status = 'resolved' WHERE status = 'closed'")
    with op.batch_alter_table('tickets', schema=None, recreate=recreate_mode()) as batch_op:
        batch_op.drop_index('ix_tickets_category_id')
        batch_op.drop_index('ix_tickets_priority')
        batch_op.drop_index('ix_tickets_reporter_id')
        batch_op.drop_index('ix_tickets_assignee_id')
        batch_op.drop_constraint(batch_op.f('ck_tickets_priority_allowed'), type_='check')
        batch_op.drop_constraint(batch_op.f('ck_tickets_status_allowed'), type_='check')
        batch_op.create_check_constraint(batch_op.f('ck_tickets_status_allowed'), OLD_STATUSES)
        batch_op.drop_constraint(batch_op.f('fk_tickets_assignee_id'), type_='foreignkey')
        batch_op.drop_constraint(batch_op.f('fk_tickets_reporter_id'), type_='foreignkey')
        batch_op.drop_constraint(batch_op.f('fk_tickets_category_id'), type_='foreignkey')
        batch_op.drop_column('updated_at')
        batch_op.drop_column('created_at')
        batch_op.drop_column('assignee_id')
        batch_op.drop_column('reporter_id')
        batch_op.drop_column('category_id')
        batch_op.drop_column('priority')
        batch_op.drop_column('description')
        batch_op.drop_column('title')
