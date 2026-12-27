import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ProcurementProfile(Base):
    __tablename__ = "procurement_profiles"
    __table_args__ = (UniqueConstraint("business_id", name="uq_procurement_profile_business"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), index=True
    )
    okpd2_codes: Mapped[list] = mapped_column(JSONB, default=list)
    procurement_law: Mapped[str] = mapped_column(String(16), default="both")
    participation_status: Mapped[str] = mapped_column(String(24), default="unknown", server_default="unknown")
    min_amount: Mapped[Decimal | None] = mapped_column(Numeric(15, 2), nullable=True)
    max_amount: Mapped[Decimal | None] = mapped_column(Numeric(15, 2), nullable=True)
    experience_years: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
