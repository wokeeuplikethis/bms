"""Add PostgreSQL lexical and trigram indexes for legal text retrieval."""

from alembic import op

revision = "0014_legal_search_indexes"
down_revision = "0013_procurement_data"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_legal_chunks_content_fts "
        "ON legal_chunks USING GIN (to_tsvector('russian', content))"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_legal_chunks_content_trgm "
        "ON legal_chunks USING GIN (content gin_trgm_ops)"
    )


def downgrade():
    op.execute("DROP INDEX IF EXISTS ix_legal_chunks_content_trgm")
    op.execute("DROP INDEX IF EXISTS ix_legal_chunks_content_fts")
