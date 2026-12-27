"""Add explicit law codes and review decisions for detected legal changes."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0023_law_codes_and_review"
down_revision = "0022_user_invitations"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("legal_documents", sa.Column("law_code", sa.String(16), nullable=True))
    op.create_index("ix_legal_documents_law_code", "legal_documents", ["law_code"])
    op.execute("""
        UPDATE legal_documents
        SET law_code = CASE
            WHEN raw_metadata->>'document_number' = '44-ФЗ' THEN '44_fz'
            WHEN raw_metadata->>'document_number' = '223-ФЗ' THEN '223_fz'
            ELSE NULL
        END
        WHERE raw_metadata ? 'document_number'
    """)

    op.add_column("legal_changes", sa.Column("previous_section_path", sa.String(300), nullable=True))
    op.add_column("legal_changes", sa.Column("review_status", sa.String(24), nullable=False, server_default="unreviewed"))
    op.add_column("legal_changes", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("legal_changes", sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.add_column("legal_changes", sa.Column("review_note", sa.Text(), nullable=True))
    op.create_index("ix_legal_changes_review_status", "legal_changes", ["review_status"])
    op.execute("""
        UPDATE legal_changes
        SET review_status = CASE WHEN is_verified THEN 'confirmed' ELSE 'unreviewed' END,
            reviewed_at = verified_at,
            reviewed_by_user_id = verified_by_user_id,
            review_note = verification_note
    """)


def downgrade():
    op.drop_index("ix_legal_changes_review_status", table_name="legal_changes")
    op.drop_column("legal_changes", "review_note")
    op.drop_column("legal_changes", "reviewed_by_user_id")
    op.drop_column("legal_changes", "reviewed_at")
    op.drop_column("legal_changes", "review_status")
    op.drop_column("legal_changes", "previous_section_path")
    op.drop_index("ix_legal_documents_law_code", table_name="legal_documents")
    op.drop_column("legal_documents", "law_code")
