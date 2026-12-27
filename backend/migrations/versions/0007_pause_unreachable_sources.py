"""Pause source feeds that failed live validation from Railway."""
from alembic import op
import sqlalchemy as sa

revision = "0007_pause_unreachable_sources"
down_revision = "0006_minfin_rss"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(sa.text("""
        UPDATE law_sources
        SET source_type = 'website',
            access_mode = 'manual',
            is_enabled = FALSE,
            last_error = 'HTTPS endpoint timed out from Railway; manual source retained'
        WHERE slug = 'official-publication'
    """))
    op.execute(sa.text("""
        UPDATE law_sources
        SET source_type = 'website',
            access_mode = 'manual',
            is_enabled = FALSE,
            last_error = 'RSS endpoint returned 404 during validation; manual source retained'
        WHERE slug = 'minfin-news'
    """))


def downgrade():
    op.execute(sa.text("""
        UPDATE law_sources
        SET source_type = 'rss',
            access_mode = 'rss',
            is_enabled = TRUE,
            last_error = NULL
        WHERE slug = 'official-publication'
    """))
    op.execute(sa.text("""
        UPDATE law_sources
        SET source_type = 'rss',
            access_mode = 'rss',
            is_enabled = TRUE,
            last_error = NULL
        WHERE slug = 'minfin-news'
    """))
