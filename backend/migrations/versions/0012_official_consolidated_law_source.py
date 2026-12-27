"""Register the official consolidated-text API for federal procurement laws."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
import uuid

revision = "0012_official_consolidated_law_source"
down_revision = "0011_legal_text_versions"
branch_labels = None
depends_on = None


def upgrade():
    op.bulk_insert(
        sa.table(
            "law_sources",
            sa.column("id", postgresql.UUID(as_uuid=True)),
            sa.column("slug", sa.String),
            sa.column("name", sa.String),
            sa.column("owner", sa.String),
            sa.column("source_type", sa.String),
            sa.column("content_class", sa.String),
            sa.column("access_mode", sa.String),
            sa.column("website_url", sa.String),
            sa.column("feed_url", sa.String),
            sa.column("allowed_host", sa.String),
            sa.column("is_enabled", sa.Boolean),
            sa.column("polling_interval_minutes", sa.Integer),
        ),
        [{
            "id": uuid.UUID("a9b5b13e-8915-4e44-82b5-000000000006"),
            "slug": "official-consolidated-laws",
            "name": "Официальный портал правовой информации — консолидированные тексты",
            "owner": "ФСО России / Официальный интернет-портал правовой информации",
            "source_type": "website",
            "content_class": "normative_acts",
            "access_mode": "pravo_consolidated",
            "website_url": "https://pravo.gov.ru/",
            "feed_url": "http://actual.pravo.gov.ru:8000/api/ebpi/attrsearch/",
            "allowed_host": "actual.pravo.gov.ru",
            "is_enabled": True,
            "polling_interval_minutes": 360,
        }],
    )


def downgrade():
    op.execute(sa.text("DELETE FROM law_sources WHERE slug = 'official-consolidated-laws'"))
