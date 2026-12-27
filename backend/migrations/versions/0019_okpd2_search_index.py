"""Index OKPD2 names for fast substring search."""
from alembic import op

revision = "0019_okpd2_search_index"
down_revision = "0018_admin_audit"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_index(
        "ix_okpd2_codes_name_trgm",
        "okpd2_codes",
        ["name"],
        postgresql_using="gin",
        postgresql_ops={"name": "gin_trgm_ops"},
    )


def downgrade():
    op.drop_index("ix_okpd2_codes_name_trgm", table_name="okpd2_codes")
