"""Add a database-backed lease for the background source scheduler."""
from alembic import op
import sqlalchemy as sa

revision = "0009_scheduler_lease"
down_revision = "0008_vetrf_html"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "scheduler_locks",
        sa.Column("lock_name", sa.String(100), primary_key=True),
        sa.Column("owner_token", sa.String(64), nullable=True),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(sa.text("""
        INSERT INTO scheduler_locks (lock_name, owner_token, locked_until)
        VALUES ('legislation-source-poll', NULL, NULL)
    """))


def downgrade():
    op.drop_table("scheduler_locks")
