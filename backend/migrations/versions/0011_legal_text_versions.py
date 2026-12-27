"""Add versioned legal text, structural chunks and detected changes."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0011_legal_text_versions"
down_revision = "0010_procurement_profile"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "legal_document_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("legal_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_label", sa.String(160), nullable=True),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("source_url", sa.String(2000), nullable=False),
        sa.Column("full_text", sa.Text(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("legal_status", sa.String(32), nullable=False, server_default="unverified"),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("document_id", "content_hash", name="uq_legal_version_document_hash"),
    )
    op.create_index("ix_legal_document_versions_document_id", "legal_document_versions", ["document_id"])
    op.create_index("ix_legal_versions_document_retrieved", "legal_document_versions", ["document_id", "retrieved_at"])

    op.create_table(
        "legal_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("legal_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("legal_document_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("section_path", sa.String(250), nullable=False),
        sa.Column("article_number", sa.String(32), nullable=True),
        sa.Column("part_number", sa.String(32), nullable=True),
        sa.Column("paragraph_number", sa.String(32), nullable=True),
        sa.Column("heading", sa.String(500), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("legal_status", sa.String(32), nullable=False, server_default="unverified"),
        sa.Column("source_url", sa.String(2000), nullable=False),
        sa.UniqueConstraint("version_id", "section_path", name="uq_legal_chunk_version_section"),
    )
    op.create_index("ix_legal_chunks_document_id", "legal_chunks", ["document_id"])
    op.create_index("ix_legal_chunks_version_id", "legal_chunks", ["version_id"])
    op.create_index("ix_legal_chunks_document_article", "legal_chunks", ["document_id", "article_number"])
    op.create_index("ix_legal_chunks_status_dates", "legal_chunks", ["legal_status", "effective_from", "effective_to"])

    op.create_table(
        "legal_changes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("legal_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("previous_version_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("legal_document_versions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("current_version_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("legal_document_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("section_path", sa.String(250), nullable=False),
        sa.Column("change_type", sa.String(32), nullable=False),
        sa.Column("before_text", sa.Text(), nullable=True),
        sa.Column("after_text", sa.Text(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_legal_changes_document_id", "legal_changes", ["document_id"])
    op.create_index("ix_legal_changes_document_detected", "legal_changes", ["document_id", "detected_at"])
    op.create_index("ix_legal_changes_effective", "legal_changes", ["effective_from"])


def downgrade():
    op.drop_table("legal_changes")
    op.drop_table("legal_chunks")
    op.drop_table("legal_document_versions")
