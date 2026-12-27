import uuid
from datetime import datetime
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ApplicabilityRule(Base):
    __tablename__ = "applicability_rules"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    topic: Mapped[str] = mapped_column(String(120))
    conditions: Mapped[dict] = mapped_column(JSONB, default=dict)
    include_terms: Mapped[list] = mapped_column(JSONB, default=list)
    exclude_terms: Mapped[list] = mapped_column(JSONB, default=list)
    weight: Mapped[int] = mapped_column(Integer, default=50)
    explanation: Mapped[str] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class ApplicabilityResult(Base):
    __tablename__ = "applicability_results"
    __table_args__ = (UniqueConstraint("business_id", "document_id", name="uq_applicability_result_business_document"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("legal_documents.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(24), index=True)
    score: Mapped[int] = mapped_column(Integer, default=0)
    matched_rules: Mapped[list] = mapped_column(JSONB, default=list)
    missing_fields: Mapped[list] = mapped_column(JSONB, default=list)
    rule_version: Mapped[int] = mapped_column(Integer, default=1)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
