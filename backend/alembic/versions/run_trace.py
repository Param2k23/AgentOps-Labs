import sqlalchemy as sa

from alembic import op

revision = "run_trace"
down_revision = "de47af914a0d"


def upgrade():
    op.add_column("evaluation_runs", sa.Column("trace", sa.JSON))
    op.add_column("evaluation_runs", sa.Column("estimated_cost", sa.Float))


def downgrade():
    op.drop_column("evaluation_runs", "estimated_cost")
    op.drop_column("evaluation_runs", "trace")
