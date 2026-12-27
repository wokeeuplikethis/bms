"""Add reversible admin user-view mode to sessions."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0004_admin_impersonation"
down_revision = "0003_legislation_monitoring"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("user_sessions", sa.Column("impersonated_user_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("user_sessions", sa.Column("impersonated_business_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("user_sessions", sa.Column("impersonation_started_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key(
        "fk_user_sessions_impersonated_user_id_users",
        "user_sessions", "users", ["impersonated_user_id"], ["id"], ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_user_sessions_impersonated_business_id_businesses",
        "user_sessions", "businesses", ["impersonated_business_id"], ["id"], ondelete="SET NULL",
    )
    op.create_index("ix_user_sessions_impersonated_user_id", "user_sessions", ["impersonated_user_id"])


def downgrade():
    op.drop_index("ix_user_sessions_impersonated_user_id", table_name="user_sessions")
    op.drop_constraint("fk_user_sessions_impersonated_business_id_businesses", "user_sessions", type_="foreignkey")
    op.drop_constraint("fk_user_sessions_impersonated_user_id_users", "user_sessions", type_="foreignkey")
    op.drop_column("user_sessions", "impersonation_started_at")
    op.drop_column("user_sessions", "impersonated_business_id")
    op.drop_column("user_sessions", "impersonated_user_id")
