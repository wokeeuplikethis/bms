"""Add official VetIS news as a monitored industry source."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
import uuid

revision = "0008_vetrf_html"
down_revision = "0007_cbr_rss"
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
            "id": uuid.UUID("a9b5b13e-8915-4e44-82b5-000000000005"),
            "slug": "vetrf-news",
            "name": "Россельхознадзор — ФГИС ВетИС",
            "owner": "Россельхознадзор / ФГБУ ВНИИЗЖ",
            "source_type": "website",
            "content_class": "official_news",
            "access_mode": "html",
            "website_url": "https://www.vetrf.ru/vetrf/news/",
            "feed_url": "https://www.vetrf.ru/vetrf/news/",
            "allowed_host": "www.vetrf.ru",
            "is_enabled": True,
            "polling_interval_minutes": 360,
        }],
    )


def downgrade():
    op.execute(sa.text("DELETE FROM law_sources WHERE slug = 'vetrf-news'"))
