"""Configure the existing FNS source with its official RSS address.

Revision ID: 0027_fns_rss_configuration
Revises: 0026_fns_official_feed
"""
from alembic import op

revision = "0027_fns_rss_configuration"
down_revision = "0026_fns_official_feed"
branch_labels = None
depends_on = None


def upgrade():
    # Keep the source disabled: Railway previously received an empty RSS channel.
    # Store the official feed address for an administrator-controlled recheck.
    op.execute("""
        UPDATE law_sources
        SET name = 'ФНС России — официальные новости',
            source_type = 'rss',
            content_class = 'official_news',
            access_mode = 'rss',
            website_url = 'https://www.nalog.gov.ru/rn77/',
            feed_url = 'https://www.nalog.gov.ru/rn77/rss/',
            allowed_host = 'www.nalog.gov.ru',
            default_territory_level = 'federal',
            default_territory_code = 'RU',
            is_enabled = FALSE,
            polling_interval_minutes = 180,
            updated_at = now()
        WHERE slug = 'fns-news'
    """)


def downgrade():
    op.execute("""
        UPDATE law_sources
        SET access_mode = 'manual',
            feed_url = NULL,
            allowed_host = NULL,
            is_enabled = FALSE,
            updated_at = now()
        WHERE slug = 'fns-news'
    """)
