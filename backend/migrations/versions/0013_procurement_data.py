"""Add procurement source, notice, contract and sync history storage."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0013_procurement_data"
down_revision = "0012_pravo_law_source"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "procurement_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("name", sa.String(250), nullable=False),
        sa.Column("website_url", sa.String(1000), nullable=False),
        sa.Column("access_mode", sa.String(32), nullable=False, server_default="registered_api"),
        sa.Column("access_status", sa.String(32), nullable=False, server_default="not_configured"),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("slug", name="uq_procurement_sources_slug"),
    )
    op.create_index("ix_procurement_sources_slug", "procurement_sources", ["slug"])
    op.bulk_insert(
        sa.table(
            "procurement_sources",
            sa.column("id", postgresql.UUID(as_uuid=True)),
            sa.column("slug", sa.String),
            sa.column("name", sa.String),
            sa.column("website_url", sa.String),
            sa.column("access_mode", sa.String),
            sa.column("access_status", sa.String),
            sa.column("is_enabled", sa.Boolean),
        ),
        [{
            "id": __import__("uuid").UUID("a9b5b13e-8915-4e44-82b5-000000000007"),
            "slug": "eis-machine-readable",
            "name": "ЕИС — машиночитаемые сведения getDocsIP / getDocsLE",
            "website_url": "https://zakupki.gov.ru/",
            "access_mode": "registered_api",
            "access_status": "registration_required",
            "is_enabled": False,
        }],
    )

    op.create_table(
        "procurement_notices",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("procurement_sources.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("external_id", sa.String(300), nullable=False),
        sa.Column("purchase_number", sa.String(100), nullable=True),
        sa.Column("procurement_law", sa.String(16), nullable=False),
        sa.Column("title", sa.String(1500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("customer_name", sa.String(1000), nullable=True),
        sa.Column("customer_inn", sa.String(12), nullable=True),
        sa.Column("region_code", sa.String(16), nullable=True),
        sa.Column("okpd2_codes", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("initial_price", sa.Numeric(18, 2), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="RUB"),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("application_deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="unknown"),
        sa.Column("notice_url", sa.String(2000), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("raw_metadata", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("source_id", "external_id", name="uq_procurement_notice_source_external"),
    )
    op.create_index("ix_procurement_notices_source_id", "procurement_notices", ["source_id"])
    op.create_index("ix_procurement_notices_purchase_number", "procurement_notices", ["purchase_number"])
    op.create_index("ix_procurement_notice_law_status_deadline", "procurement_notices", ["procurement_law", "status", "application_deadline"])
    op.create_index("ix_procurement_notice_region_published", "procurement_notices", ["region_code", "published_at"])

    op.create_table(
        "procurement_contracts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("procurement_sources.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("external_id", sa.String(300), nullable=False),
        sa.Column("purchase_number", sa.String(100), nullable=True),
        sa.Column("procurement_law", sa.String(16), nullable=False),
        sa.Column("customer_name", sa.String(1000), nullable=True),
        sa.Column("customer_inn", sa.String(12), nullable=True),
        sa.Column("supplier_inn", sa.String(12), nullable=True),
        sa.Column("okpd2_codes", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("contract_price", sa.Numeric(18, 2), nullable=True),
        sa.Column("signed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("region_code", sa.String(16), nullable=True),
        sa.Column("contract_url", sa.String(2000), nullable=False),
        sa.Column("raw_metadata", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("source_id", "external_id", name="uq_procurement_contract_source_external"),
    )
    op.create_index("ix_procurement_contracts_source_id", "procurement_contracts", ["source_id"])
    op.create_index("ix_procurement_contracts_purchase_number", "procurement_contracts", ["purchase_number"])
    op.create_index("ix_procurement_contract_customer_inn", "procurement_contracts", ["customer_inn"])
    op.create_index("ix_procurement_contract_law_signed", "procurement_contracts", ["procurement_law", "signed_at"])

    op.create_table(
        "procurement_sync_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("procurement_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("items_seen", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("items_created", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("items_updated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_procurement_sync_runs_source_id", "procurement_sync_runs", ["source_id"])


def downgrade():
    op.drop_table("procurement_sync_runs")
    op.drop_table("procurement_contracts")
    op.drop_table("procurement_notices")
    op.drop_table("procurement_sources")
