"""Recalculate persisted business applicability after sector-rule refinements.

Revision ID: 0029_recalculate_applicability
Revises: 0028_refine_sector_applicability
"""
from alembic import op
from sqlalchemy.orm import Session

from app.services.applicability import recalculate_applicability

revision = "0029_recalculate_applicability"
down_revision = "0028_refine_sector_applicability"
branch_labels = None
depends_on = None


def upgrade():
    # Rule changes must affect persisted results and signals immediately, not
    # only after a user happens to open the business feed.
    with Session(bind=op.get_bind(), join_transaction_mode="create_savepoint") as db:
        recalculate_applicability(db)
        db.flush()
        db.commit()


def downgrade():
    # Applicability results are derived data. A downgrade does not attempt to
    # reconstruct the previous rule-evaluation state.
    pass
