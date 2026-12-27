"""Add legal change verification audit fields."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0015_legal_change_review"
down_revision = "0014_legal_search_indexes"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("legal_changes", sa.Column("verified_by_user_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("legal_changes", sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("legal_changes", sa.Column("verification_note", sa.Text(), nullable=True))
    op.create_foreign_key(
        "fk_legal_changes_verified_by_user",
        "legal_changes",
        "users",
        ["verified_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_legal_changes_verified_at", "legal_changes", ["is_verified", "verified_at"])


def downgrade():
    op.drop_index("ix_legal_changes_verified_at", table_name="legal_changes")
    op.drop_constraint("fk_legal_changes_verified_by_user", "legal_changes", type_="foreignkey")
    op.drop_column("legal_changes", "verification_note")
    op.drop_column("legal_changes", "verified_at")
    op.drop_column("legal_changes", "verified_by_user_id")
