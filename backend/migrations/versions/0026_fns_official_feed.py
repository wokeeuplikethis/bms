"""Add the official Federal Tax Service news feed.

Revision ID: 0026_fns_official_feed
Revises: 0025_source_scope_defaults
"""
from alembic import op

revision = "0026_fns_official_feed"
down_revision = "0025_source_scope_defaults"
branch_labels = None
depends_on = None


def upgrade():
    # The RSS link is published on the official FNS website. Items are imported
    # as informational publications, never as verified legal acts.
    op.execute("""
        INSERT INTO law_sources (
            id, slug, name, owner, source_type, content_class, access_mode,
            website_url, feed_url, allowed_host,
            default_territory_level, default_territory_code,
            is_enabled, polling_interval_minutes
        )
        VALUES (
            gen_random_uuid(),
            'fns-news',
            'ФНС России — официальные новости',
            'Федеральная налоговая служба',
            'rss',
            'official_news',
            'rss',
            'https://www.nalog.gov.ru/rn77/',
            'https://www.nalog.gov.ru/rn77/rss/',
            'www.nalog.gov.ru',
            'federal',
            'RU',
            FALSE,
            180
        )
        ON CONFLICT (slug) DO NOTHING
    """)


def downgrade():
    # Preserve collected documents and source history; disable rather than delete.
    op.execute("""
        UPDATE law_sources
        SET is_enabled = FALSE
        WHERE slug = 'fns-news'
    """)
