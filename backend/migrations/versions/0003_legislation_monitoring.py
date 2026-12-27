"""Add official source registry and ingested publications."""
from alembic import op
import uuid
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003_legislation_monitoring"
down_revision = "0002_login_attempts"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "law_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("name", sa.String(250), nullable=False),
        sa.Column("owner", sa.String(160), nullable=False),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("content_class", sa.String(40), nullable=False),
        sa.Column("access_mode", sa.String(32), nullable=False),
        sa.Column("website_url", sa.String(1000), nullable=False),
        sa.Column("feed_url", sa.String(1000)),
        sa.Column("allowed_host", sa.String(255)),
        sa.Column("is_enabled", sa.Boolean(), nullable=False),
        sa.Column("polling_interval_minutes", sa.Integer(), nullable=False),
        sa.Column("last_checked_at", sa.DateTime(timezone=True)),
        sa.Column("last_success_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_law_sources_slug", "law_sources", ["slug"], unique=True)

    op.create_table(
        "legal_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("law_sources.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("external_id", sa.String(1200), nullable=False),
        sa.Column("title", sa.String(1000), nullable=False),
        sa.Column("summary", sa.Text()),
        sa.Column("document_url", sa.String(2000), nullable=False),
        sa.Column("document_type", sa.String(40), nullable=False),
        sa.Column("legal_status", sa.String(40), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("raw_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("source_id", "external_id", name="uq_legal_document_source_external"),
    )
    op.create_index("ix_legal_documents_source_id", "legal_documents", ["source_id"])
    op.create_index("ix_legal_documents_published_at", "legal_documents", ["published_at"])

    op.create_table(
        "source_sync_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("law_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("items_seen", sa.Integer(), nullable=False),
        sa.Column("items_created", sa.Integer(), nullable=False),
        sa.Column("items_updated", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text()),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_source_sync_runs_source_id", "source_sync_runs", ["source_id"])

    op.bulk_insert(
        sa.table("law_sources",
            sa.column("id", postgresql.UUID(as_uuid=True)), sa.column("slug", sa.String),
            sa.column("name", sa.String), sa.column("owner", sa.String), sa.column("source_type", sa.String),
            sa.column("content_class", sa.String), sa.column("access_mode", sa.String),
            sa.column("website_url", sa.String), sa.column("feed_url", sa.String),
            sa.column("allowed_host", sa.String), sa.column("is_enabled", sa.Boolean),
            sa.column("polling_interval_minutes", sa.Integer)),
        [
            {"id": uuid.UUID("a9b5b13e-8915-4e44-82b5-000000000001"), "slug": "fns-news",
             "name": "Федеральная налоговая служба — новости", "owner": "ФНС России",
             "source_type": "rss", "content_class": "official_news", "access_mode": "rss",
             "website_url": "https://www.nalog.gov.ru/", "feed_url": "https://www.nalog.gov.ru/rn77/rss/",
             "allowed_host": "www.nalog.gov.ru", "is_enabled": True, "polling_interval_minutes": 360},
            {"id": uuid.UUID("a9b5b13e-8915-4e44-82b5-000000000002"), "slug": "official-publication",
             "name": "Официальный интернет-портал правовой информации", "owner": "Государственная система правовой информации",
             "source_type": "website", "content_class": "normative_acts", "access_mode": "manual",
             "website_url": "https://pravo.gov.ru/", "feed_url": None,
             "allowed_host": "publication.pravo.gov.ru", "is_enabled": False, "polling_interval_minutes": 60},
        ],
    )


def downgrade():
    op.drop_index("ix_source_sync_runs_source_id", table_name="source_sync_runs")
    op.drop_table("source_sync_runs")
    op.drop_index("ix_legal_documents_published_at", table_name="legal_documents")
    op.drop_index("ix_legal_documents_source_id", table_name="legal_documents")
    op.drop_table("legal_documents")
    op.drop_index("ix_law_sources_slug", table_name="law_sources")
    op.drop_table("law_sources")
