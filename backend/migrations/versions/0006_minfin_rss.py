"""Add HTTPS Minfin official news feed for the source registry."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
import uuid

revision = "0006_minfin_rss"
down_revision = "0005_official_portal_rss"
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
            "id": uuid.UUID("a9b5b13e-8915-4e44-82b5-000000000003"),
            "slug": "minfin-news",
            "name": "Минфин России — пресс-центр",
            "owner": "Министерство финансов Российской Федерации",
            "source_type": "rss",
            "content_class": "official_news",
            "access_mode": "rss",
            "website_url": "https://minfin.gov.ru/ru/press-center/",
            "feed_url": "https://minfin.gov.ru/ru/press-center/rss/",
            "allowed_host": "minfin.gov.ru",
            "is_enabled": True,
            "polling_interval_minutes": 360,
        }],
    )


def downgrade():
    op.execute(sa.text("DELETE FROM law_sources WHERE slug = 'minfin-news'"))
