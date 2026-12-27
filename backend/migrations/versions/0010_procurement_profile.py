"""Add procurement profile for each business."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0010_procurement_profile"
down_revision = "0009_scheduler_lease"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "procurement_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("okpd2_codes", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("procurement_law", sa.String(length=16), nullable=False, server_default="both"),
        sa.Column("min_amount", sa.Numeric(15, 2), nullable=True),
        sa.Column("max_amount", sa.Numeric(15, 2), nullable=True),
        sa.Column("experience_years", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("business_id", name="uq_procurement_profile_business"),
    )
    op.create_index("ix_procurement_profiles_business_id", "procurement_profiles", ["business_id"])


def downgrade():
    op.drop_index("ix_procurement_profiles_business_id", table_name="procurement_profiles")
    op.drop_table("procurement_profiles")
