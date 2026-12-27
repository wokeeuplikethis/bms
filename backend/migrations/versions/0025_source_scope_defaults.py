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
    op.execute("""
        UPDATE legal_documents AS d
        SET territory_level = s.default_territory_level,
            territory_code = s.default_territory_code
        FROM law_sources AS s
        WHERE d.source_id = s.id
          AND d.territory_level = 'unknown'
          AND s.default_territory_level <> 'unknown'
          AND s.default_territory_code IS NOT NULL
    """)
    op.execute("""
        UPDATE legal_documents AS d
        SET topics = COALESCE((
            SELECT jsonb_agg(DISTINCT r.topic)
            FROM applicability_rules AS r
            CROSS JOIN LATERAL jsonb_array_elements_text(r.include_terms) AS term(value)
            WHERE r.is_active
              AND term.value <> ''
              AND position(lower(term.value) in lower(coalesce(d.title, '') || ' ' || coalesce(d.summary, ''))) > 0
              AND NOT EXISTS (
                  SELECT 1
                  FROM jsonb_array_elements_text(r.exclude_terms) AS excluded(value)
                  WHERE excluded.value <> ''
                    AND position(lower(excluded.value) in lower(coalesce(d.title, '') || ' ' || coalesce(d.summary, ''))) > 0
              )
        ), '[]'::jsonb)
        WHERE d.topics = '[]'::jsonb
    """)


def downgrade():
    op.drop_constraint("fk_law_source_default_territory", "law_sources", type_="foreignkey")
    op.drop_column("law_sources", "default_territory_code")
    op.drop_column("law_sources", "default_territory_level")
