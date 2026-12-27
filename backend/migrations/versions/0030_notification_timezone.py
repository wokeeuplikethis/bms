"""Add user timezone to notification preferences.

Revision ID: 0030_notification_timezone
Revises: 0029_recalculate_applicability
"""
from alembic import op
import sqlalchemy as sa

revision = "0030_notification_timezone"
down_revision = "0029_recalculate_applicability"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "notification_preferences",
        sa.Column("timezone_name", sa.String(length=64), nullable=False, server_default="Europe/Moscow"),
    )


def downgrade():
    op.drop_column("notification_preferences", "timezone_name")
