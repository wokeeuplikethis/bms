"""Enable HTTPS RSS for official publication portal and park empty FNS feed."""
from alembic import op
import sqlalchemy as sa

revision = "0005_official_portal_rss"
down_revision = "0004_admin_impersonation"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(sa.text("""
        UPDATE law_sources
        SET source_type = 'website',
            access_mode = 'manual',
            is_enabled = FALSE,
            last_error = 'RSS endpoint returned an empty channel during validation; manual source retained'
        WHERE slug = 'fns-news'
    """))
    op.execute(sa.text("""
        UPDATE law_sources
        SET source_type = 'rss',
            access_mode = 'rss',
            feed_url = 'https://publication.pravo.gov.ru/api/rss?pageSize=200',
            allowed_host = 'publication.pravo.gov.ru',
            is_enabled = TRUE,
            polling_interval_minutes = 60,
            last_error = NULL
        WHERE slug = 'official-publication'
    """))


def downgrade():
    op.execute(sa.text("""
        UPDATE law_sources
        SET source_type = 'rss',
            access_mode = 'rss',
            is_enabled = TRUE,
            last_error = NULL
        WHERE slug = 'fns-news'
    """))
    op.execute(sa.text("""
        UPDATE law_sources
        SET source_type = 'website',
            access_mode = 'manual',
            feed_url = NULL,
            is_enabled = FALSE,
            polling_interval_minutes = 60,
            last_error = NULL
        WHERE slug = 'official-publication'
    """))
