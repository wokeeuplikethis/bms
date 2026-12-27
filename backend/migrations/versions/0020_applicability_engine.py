"""Add data-driven applicability rules, territory references and procurement participation."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
import uuid

revision = "0020_applicability_engine"
down_revision = "0019_okpd2_search_index"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "territories",
        sa.Column("code", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(300), nullable=False),
        sa.Column("level", sa.String(20), nullable=False),
        sa.Column("parent_code", sa.String(32), sa.ForeignKey("territories.code", ondelete="RESTRICT"), nullable=True),
        sa.Column("source_name", sa.String(200), nullable=False, server_default="Росстат · ОКТМО"),
        sa.Column("source_url", sa.String(1000), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_territories_level", "territories", ["level"])
    op.create_index("ix_territories_parent_code", "territories", ["parent_code"])
    op.execute("""
        INSERT INTO territories (code, name, level, parent_code, source_name, source_url)
        VALUES ('RU', 'Российская Федерация', 'country', NULL, 'Код страны ISO 3166-1', 'https://rosstat.gov.ru/opendata/7708234640-oktmo')
        ON CONFLICT (code) DO NOTHING
    """)
    op.execute("""
        INSERT INTO territories (code, name, level, parent_code, source_name)
        SELECT code, name, 'region', 'RU', 'Legacy regions table'
        FROM regions
        ON CONFLICT (code) DO NOTHING
    """)

    op.add_column("businesses", sa.Column("country_code", sa.String(2), nullable=False, server_default="RU"))
    op.add_column("businesses", sa.Column("municipality_code", sa.String(32), nullable=True))
    op.add_column("businesses", sa.Column("region_territory_code", sa.String(32), nullable=True))
    op.create_foreign_key("fk_business_municipality_territory", "businesses", "territories", ["municipality_code"], ["code"], ondelete="SET NULL")
    op.create_foreign_key("fk_business_region_territory", "businesses", "territories", ["region_territory_code"], ["code"], ondelete="SET NULL")

    op.add_column("legal_documents", sa.Column("territory_level", sa.String(20), nullable=False, server_default="unknown"))
    op.add_column("legal_documents", sa.Column("territory_code", sa.String(32), nullable=True))
    op.add_column("legal_documents", sa.Column("topics", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")))
    op.add_column("legal_documents", sa.Column("legal_forms", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")))
    op.add_column("legal_documents", sa.Column("procurement_law", sa.String(16), nullable=True))
    op.create_foreign_key("fk_legal_document_territory", "legal_documents", "territories", ["territory_code"], ["code"], ondelete="SET NULL")

    op.add_column("procurement_profiles", sa.Column("participation_status", sa.String(24), nullable=False, server_default="unknown"))
    op.execute("""
        UPDATE legal_documents
        SET territory_level = 'federal',
            territory_code = 'RU',
            procurement_law = CASE
                WHEN title ILIKE '%44-ФЗ%' THEN '44_fz'
                WHEN title ILIKE '%223-ФЗ%' THEN '223_fz'
                ELSE NULL
            END
        WHERE raw_metadata ->> 'adapter' = 'actual-pravo-ebpi'
    """)

    op.create_table(
        "applicability_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.String(100), nullable=False, unique=True),
        sa.Column("topic", sa.String(120), nullable=False),
        sa.Column("conditions", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("include_terms", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("exclude_terms", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("weight", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_applicability_rules_slug", "applicability_rules", ["slug"])

    op.create_table(
        "applicability_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("legal_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("matched_rules", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("missing_fields", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("rule_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("business_id", "document_id", name="uq_applicability_result_business_document"),
    )
    op.create_index("ix_applicability_results_business_id", "applicability_results", ["business_id"])
    op.create_index("ix_applicability_results_document_id", "applicability_results", ["document_id"])
    op.create_index("ix_applicability_results_status", "applicability_results", ["status"])

    rules = [
        ("dairy-veterinary", "ветеринарный контроль", {"okved_prefixes": ["10.51", "10.52"]}, ["описи животных", "дойных животных", "меркур", "ветеринар", "молокопереработ"], ["веста"], 80, "Правило перенесено из прежнего отраслевого отбора. Применяется к профилю с указанными кодами ОКВЭД и ветеринарной тематике."),
        ("dairy-marking", "маркировка молочной продукции", {"okved_prefixes": ["10.51", "10.52"]}, ["маркировк", "честный знак", "молочной продукции", "молочная продукция"], [], 80, "Правило перенесено из прежнего отраслевого отбора. Требует проверки конкретного требования в первоисточнике."),
        ("dairy-safety", "безопасность молочной продукции", {"okved_prefixes": ["10.51", "10.52"]}, ["тр тс 033", "безопасности молока", "молочн", "сыр"], [], 80, "Правило перенесено из прежнего отраслевого отбора. Требует проверки конкретного требования в первоисточнике."),
        ("procurement-laws", "государственные и корпоративные закупки", {"procurement_participation": ["planning", "participating"]}, ["44-фз", "223-фз", "госзакуп", "закупк", "контрактной системе", "единой информационной системе в сфере закупок"], [], 70, "Показывать закупочные изменения только бизнесам, которые планируют участвовать или уже участвуют в закупках."),
        ("usn-tax", "налоги и УСН", {"tax_regimes": ["USN"]}, ["усн", "упрощеннои систем", "упрощенной систем", "упрощенная система налогообложения"], [], 70, "Правило касается только профилей с подтверждённым налоговым режимом УСН."),
    ]
    for slug, topic, conditions, terms, excludes, weight, explanation in rules:
        op.bulk_insert(
            sa.table(
                "applicability_rules",
                sa.column("id", postgresql.UUID(as_uuid=True)),
                sa.column("slug", sa.String),
                sa.column("topic", sa.String),
                sa.column("conditions", postgresql.JSONB),
                sa.column("include_terms", postgresql.JSONB),
                sa.column("exclude_terms", postgresql.JSONB),
                sa.column("weight", sa.Integer),
                sa.column("explanation", sa.Text),
                sa.column("version", sa.Integer),
                sa.column("is_active", sa.Boolean),
            ),
            [{
                "id": uuid.uuid5(uuid.NAMESPACE_URL, "bms:applicability:" + slug),
                "slug": slug,
                "topic": topic,
                "conditions": conditions,
                "include_terms": terms,
                "exclude_terms": excludes,
                "weight": weight,
                "explanation": explanation,
                "version": 1,
                "is_active": True,
            }],
        )


def downgrade():
    op.drop_index("ix_applicability_results_status", table_name="applicability_results")
    op.drop_index("ix_applicability_results_document_id", table_name="applicability_results")
    op.drop_index("ix_applicability_results_business_id", table_name="applicability_results")
    op.drop_table("applicability_results")
    op.drop_index("ix_applicability_rules_slug", table_name="applicability_rules")
    op.drop_table("applicability_rules")
    op.drop_column("procurement_profiles", "participation_status")
    op.drop_constraint("fk_legal_document_territory", "legal_documents", type_="foreignkey")
    op.drop_column("legal_documents", "procurement_law")
    op.drop_column("legal_documents", "legal_forms")
    op.drop_column("legal_documents", "topics")
    op.drop_column("legal_documents", "territory_code")
    op.drop_column("legal_documents", "territory_level")
    op.drop_constraint("fk_business_region_territory", "businesses", type_="foreignkey")
    op.drop_constraint("fk_business_municipality_territory", "businesses", type_="foreignkey")
    op.drop_column("businesses", "region_territory_code")
    op.drop_column("businesses", "municipality_code")
    op.drop_column("businesses", "country_code")
    op.drop_index("ix_territories_parent_code", table_name="territories")
    op.drop_index("ix_territories_level", table_name="territories")
    op.drop_table("territories")
