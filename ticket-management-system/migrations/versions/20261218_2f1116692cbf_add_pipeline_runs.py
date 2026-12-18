"""add the pipeline run log: pipeline_runs and pipeline_rejections (app.etl)

Revision ID: 2f1116692cbf
Revises: 929260df3cf2
Create Date: 2026-12-18 16:07:21.867997

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2f1116692cbf'
down_revision: Union[str, Sequence[str], None] = '929260df3cf2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('pipeline_runs',
    sa.Column('run_id', sa.Integer(), nullable=False),
    sa.Column('source_kind', sa.String(length=10), nullable=False),
    sa.Column('source_name', sa.String(length=255), nullable=False),
    sa.Column('source_checksum', sa.String(length=64), nullable=False),
    sa.Column('status', sa.String(length=20), server_default='running', nullable=False),
    sa.Column('strict', sa.Boolean(), server_default=sa.false(), nullable=False),
    sa.Column('completed_stages', sa.JSON(), nullable=False),
    sa.Column('failed_stage', sa.String(length=20), nullable=True),
    sa.Column('error', sa.Text(), nullable=True),
    sa.Column('load_attempts', sa.Integer(), server_default='0', nullable=False),
    sa.Column('records_read', sa.Integer(), server_default='0', nullable=False),
    sa.Column('duplicates', sa.Integer(), server_default='0', nullable=False),
    sa.Column('rejected', sa.Integer(), server_default='0', nullable=False),
    sa.Column('accepted', sa.Integer(), server_default='0', nullable=False),
    sa.Column('inserted', sa.Integer(), server_default='0', nullable=False),
    sa.Column('updated', sa.Integer(), server_default='0', nullable=False),
    sa.Column('unchanged', sa.Integer(), server_default='0', nullable=False),
    sa.Column('failed', sa.Integer(), server_default='0', nullable=False),
    sa.Column('metrics', sa.JSON(), nullable=True),
    sa.Column('log', sa.JSON(), nullable=False),
    sa.Column('triggered_by', sa.Integer(), nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("source_kind IN ('csv', 'json', 'api')", name=op.f('ck_pipeline_runs_source_kind_allowed')),
    sa.CheckConstraint("status IN ('running', 'succeeded', 'failed', 'blocked', 'skipped')", name=op.f('ck_pipeline_runs_status_allowed')),
    sa.ForeignKeyConstraint(['triggered_by'], ['users.user_id'], name=op.f('fk_pipeline_runs_triggered_by')),
    sa.PrimaryKeyConstraint('run_id', name=op.f('pk_pipeline_runs'))
    )
    with op.batch_alter_table('pipeline_runs', schema=None) as batch_op:
        batch_op.create_index('ix_pipeline_runs_source_checksum', ['source_checksum'], unique=False)
        batch_op.create_index('ix_pipeline_runs_started_at', ['started_at'], unique=False)

    op.create_table('pipeline_rejections',
    sa.Column('rejection_id', sa.Integer(), nullable=False),
    sa.Column('run_id', sa.Integer(), nullable=False),
    sa.Column('row_number', sa.Integer(), nullable=False),
    sa.Column('ticket_id', sa.String(length=20), nullable=True),
    sa.Column('kind', sa.String(length=20), nullable=False),
    sa.Column('rule', sa.String(length=40), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('record', sa.JSON(), nullable=False),
    sa.CheckConstraint("kind IN ('duplicate', 'contract', 'business_rule')", name=op.f('ck_pipeline_rejections_kind_allowed')),
    sa.ForeignKeyConstraint(['run_id'], ['pipeline_runs.run_id'], name=op.f('fk_pipeline_rejections_run_id'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('rejection_id', name=op.f('pk_pipeline_rejections'))
    )
    with op.batch_alter_table('pipeline_rejections', schema=None) as batch_op:
        batch_op.create_index('ix_pipeline_rejections_rule', ['rule'], unique=False)
        batch_op.create_index('ix_pipeline_rejections_run_id_row_number', ['run_id', 'row_number'], unique=False)



def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('pipeline_rejections', schema=None) as batch_op:
        batch_op.drop_index('ix_pipeline_rejections_run_id_row_number')
        batch_op.drop_index('ix_pipeline_rejections_rule')

    op.drop_table('pipeline_rejections')
    with op.batch_alter_table('pipeline_runs', schema=None) as batch_op:
        batch_op.drop_index('ix_pipeline_runs_started_at')
        batch_op.drop_index('ix_pipeline_runs_source_checksum')

    op.drop_table('pipeline_runs')
