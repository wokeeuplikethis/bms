"""Add unified business signals, tasks and transparent scoring configuration."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0021_business_signals"
down_revision = "0020_applicability_engine"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "business_deadlines",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("deadline_type", sa.String(32), nullable=False, server_default="user_task"),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_url", sa.String(2000), nullable=True),
        sa.Column("source_label", sa.String(300), nullable=True),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_business_deadlines_business_id", "business_deadlines", ["business_id"])
    op.create_index("ix_business_deadlines_due_at", "business_deadlines", ["due_at"])

    op.create_table(
        "signal_scoring_config",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("urgency_weight", sa.Numeric(5, 4), nullable=False, server_default="0.55"),
        sa.Column("impact_weight", sa.Numeric(5, 4), nullable=False, server_default="0.45"),
        sa.Column("profile_completeness_weight", sa.Numeric(5, 4), nullable=False, server_default="0.40"),
        sa.Column("match_quality_weight", sa.Numeric(5, 4), nullable=False, server_default="0.35"),
        sa.Column("verification_weight", sa.Numeric(5, 4), nullable=False, server_default="0.25"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.execute("""
        INSERT INTO signal_scoring_config
        (id, urgency_weight, impact_weight, profile_completeness_weight, match_quality_weight, verification_weight, version)
        VALUES (1, 0.55, 0.45, 0.40, 0.35, 0.25, 1)
    """)

    op.create_table(
        "signals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("signal_type", sa.String(32), nullable=False),
        sa.Column("dedup_key", sa.String(300), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("what_happened", sa.Text(), nullable=False),
        sa.Column("why_relevant", sa.Text(), nullable=False),
        sa.Column("recommended_action", sa.Text(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("significance", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("urgency_score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("impact_score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("confidence", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("confidence_breakdown", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("scoring_breakdown", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("sources", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("verification_status", sa.String(24), nullable=False, server_default="unverified"),
        sa.Column("status", sa.String(24), nullable=False, server_default="new"),
        sa.Column("not_relevant_reason", sa.Text(), nullable=True),
        sa.Column("source_document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("legal_documents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source_legal_change_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("legal_changes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source_procurement_notice_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("procurement_notices.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source_deadline_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("business_deadlines.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("business_id", "dedup_key", name="uq_signal_business_dedup"),
    )
    op.create_index("ix_signals_business_id", "signals", ["business_id"])
    op.create_index("ix_signals_signal_type", "signals", ["signal_type"])
    op.create_index("ix_signals_due_at", "signals", ["due_at"])
    op.create_index("ix_signals_verification_status", "signals", ["verification_status"])
    op.create_index("ix_signals_status", "signals", ["status"])


def downgrade():
    op.drop_index("ix_signals_status", table_name="signals")
    op.drop_index("ix_signals_verification_status", table_name="signals")
    op.drop_index("ix_signals_due_at", table_name="signals")
    op.drop_index("ix_signals_signal_type", table_name="signals")
    op.drop_index("ix_signals_business_id", table_name="signals")
    op.drop_table("signals")
    op.drop_table("signal_scoring_config")
    op.drop_index("ix_business_deadlines_due_at", table_name="business_deadlines")
    op.drop_index("ix_business_deadlines_business_id", table_name="business_deadlines")
    op.drop_table("business_deadlines")
