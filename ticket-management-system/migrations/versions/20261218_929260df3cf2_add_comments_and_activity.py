"""add ticket comments and the activity log

Revision ID: 929260df3cf2
Revises: 32459e2c7dac
Create Date: 2026-12-18 09:20:00.000000

Ticket management, step 3 (expand): the conversation and the audit trail.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '929260df3cf2'
down_revision: Union[str, Sequence[str], None] = '32459e2c7dac'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('ticket_comments',
    sa.Column('comment_id', sa.Integer(), nullable=False),
    sa.Column('ticket_id', sa.String(length=20), nullable=False),
    sa.Column('author_id', sa.Integer(), nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.CheckConstraint('length(body) > 0', name=op.f('ck_ticket_comments_body_not_empty')),
    sa.ForeignKeyConstraint(['author_id'], ['users.user_id'], name=op.f('fk_ticket_comments_author_id')),
    sa.ForeignKeyConstraint(['ticket_id'], ['tickets.ticket_id'], name=op.f('fk_ticket_comments_ticket_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('comment_id', name=op.f('pk_ticket_comments'))
    )
    with op.batch_alter_table('ticket_comments', schema=None) as batch_op:
        batch_op.create_index('ix_ticket_comments_ticket_id_created_at', ['ticket_id', 'created_at'], unique=False)

    op.create_table('ticket_activity',
    sa.Column('activity_id', sa.Integer(), nullable=False),
    sa.Column('ticket_id', sa.String(length=20), nullable=False),
    sa.Column('actor_id', sa.Integer(), nullable=True),
    sa.Column('action', sa.String(length=30), nullable=False),
    sa.Column('field', sa.String(length=30), nullable=True),
    sa.Column('old_value', sa.Text(), nullable=True),
    sa.Column('new_value', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.ForeignKeyConstraint(['actor_id'], ['users.user_id'], name=op.f('fk_ticket_activity_actor_id')),
    sa.PrimaryKeyConstraint('activity_id', name=op.f('pk_ticket_activity'))
    )
    with op.batch_alter_table('ticket_activity', schema=None) as batch_op:
        batch_op.create_index('ix_ticket_activity_created_at', ['created_at'], unique=False)
        batch_op.create_index('ix_ticket_activity_ticket_id', ['ticket_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('ticket_activity', schema=None) as batch_op:
        batch_op.drop_index('ix_ticket_activity_ticket_id')
        batch_op.drop_index('ix_ticket_activity_created_at')
    op.drop_table('ticket_activity')
    with op.batch_alter_table('ticket_comments', schema=None) as batch_op:
        batch_op.drop_index('ix_ticket_comments_ticket_id_created_at')
    op.drop_table('ticket_comments')
