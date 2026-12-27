"""Configure default territorial scope for official federal feeds.

Revision ID: 0025_source_scope_defaults
Revises: 0024_applicability_rule_coverage
"""
from alembic import op
import sqlalchemy as sa

revision = "0025_source_scope_defaults"
down_revision = "0024_applicability_rule_coverage"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("law_sources", sa.Column("default_territory_level", sa.String(20), nullable=False, server_default="unknown"))
    op.add_column("law_sources", sa.Column("default_territory_code", sa.String(32), nullable=True))
    op.create_foreign_key(
        "fk_law_source_default_territory", "law_sources", "territories",
        ["default_territory_code"], ["code"], ondelete="SET NULL",
    )
    # These are federal public bodies and their feeds are configured as nationwide
    # information sources. Individual legal scope still requires document review.
    op.execute("""
        UPDATE law_sources
        SET default_territory_level = 'federal', default_territory_code = 'RU'
        WHERE slug IN ('cbr-news', 'vetrf-news', 'official-consolidated-laws')
    """)


def downgrade():
    op.drop_constraint("fk_law_source_default_territory", "law_sources", type_="foreignkey")
    op.drop_column("law_sources", "default_territory_code")
    op.drop_column("law_sources", "default_territory_level")
