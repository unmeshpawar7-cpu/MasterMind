"""One receipt per confirmed assistant operation."""
from alembic import op
import sqlalchemy as sa

revision = "b428731d9aa1"
down_revision = "2f1116692cbf"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("assistant_actions",
        sa.Column("actor_id", sa.Integer, primary_key=True),
        sa.Column("request_id", sa.String(36), primary_key=True),
        sa.Column("operation", sa.String(20), nullable=False),
        sa.Column("ticket_id", sa.String(32), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))


def downgrade():
    op.drop_table("assistant_actions")
