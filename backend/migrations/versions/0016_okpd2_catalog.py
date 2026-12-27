"""Add versioned OKPD2 catalog."""
from alembic import op
import sqlalchemy as sa

revision = "0016_okpd2_catalog"
down_revision = "0015_legal_change_review"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "okpd2_codes",
        sa.Column("code", sa.String(24), primary_key=True),
        sa.Column("name", sa.String(1000), nullable=False),
        sa.Column("parent_code", sa.String(24), sa.ForeignKey("okpd2_codes.code", ondelete="SET NULL"), nullable=True),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("valid_from", sa.Date(), nullable=True),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("source_version", sa.String(160), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_okpd2_codes_parent_code", "okpd2_codes", ["parent_code"])
    op.create_index("ix_okpd2_codes_is_active", "okpd2_codes", ["is_active"])
    op.create_table(
        "okpd2_catalog_meta",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_name", sa.String(160), nullable=False, server_default="Росстат"),
        sa.Column("source_url", sa.String(1000), nullable=False),
        sa.Column("source_version", sa.String(160), nullable=True),
        sa.Column("source_updated", sa.Date(), nullable=True),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("records", sa.Integer(), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_okpd2_catalog_meta_singleton"),
    )


def downgrade():
    op.drop_table("okpd2_catalog_meta")
    op.drop_index("ix_okpd2_codes_is_active", table_name="okpd2_codes")
    op.drop_index("ix_okpd2_codes_parent_code", table_name="okpd2_codes")
    op.drop_table("okpd2_codes")
