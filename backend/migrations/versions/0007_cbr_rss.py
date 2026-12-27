"""Use verified HTTPS Central Bank news feed; park unavailable RSS endpoints."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
import uuid

revision = "0007_cbr_rss"
down_revision = "0007_pause_unreachable_sources"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(sa.text("""
        UPDATE law_sources
        SET source_type = 'website',
            access_mode = 'manual',
            is_enabled = FALSE,
            last_error = 'HTTPS RSS endpoint returned an error during validation; manual source retained'
        WHERE slug = 'minfin-news'
    """))
    op.execute(sa.text("""
        UPDATE law_sources
        SET source_type = 'website',
            access_mode = 'manual',
            is_enabled = FALSE,
            last_error = 'HTTPS RSS endpoint timed out during validation; manual source retained'
        WHERE slug = 'official-publication'
    """))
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
            "id": uuid.UUID("a9b5b13e-8915-4e44-82b5-000000000004"),
            "slug": "cbr-news",
            "name": "Банк России — новости",
            "owner": "Центральный банк Российской Федерации",
            "source_type": "rss",
            "content_class": "official_news",
            "access_mode": "rss",
            "website_url": "https://www.cbr.ru/",
            "feed_url": "https://www.cbr.ru/rss/RssNews",
            "allowed_host": "www.cbr.ru",
            "is_enabled": True,
            "polling_interval_minutes": 360,
        }],
    )


def downgrade():
    op.execute(sa.text("DELETE FROM law_sources WHERE slug = 'cbr-news'"))
    op.execute(sa.text("""
        UPDATE law_sources
        SET source_type = 'rss', access_mode = 'rss', is_enabled = TRUE, last_error = NULL
        WHERE slug = 'minfin-news'
    """))
    op.execute(sa.text("""
        UPDATE law_sources
        SET source_type = 'rss', access_mode = 'rss', is_enabled = TRUE, last_error = NULL
        WHERE slug = 'official-publication'
    """))
