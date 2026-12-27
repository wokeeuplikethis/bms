import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ProcurementSource(Base):
    __tablename__ = "procurement_sources"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(250))
    website_url: Mapped[str] = mapped_column(String(1000))
    access_mode: Mapped[str] = mapped_column(String(32), default="registered_api")
    access_status: Mapped[str] = mapped_column(String(32), default="not_configured")
    is_enabled: Mapped[bool] = mapped_column(default=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProcurementNotice(Base):
    __tablename__ = "procurement_notices"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_procurement_notice_source_external"),
        Index("ix_procurement_notice_law_status_deadline", "procurement_law", "status", "application_deadline"),
        Index("ix_procurement_notice_region_published", "region_code", "published_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("procurement_sources.id", ondelete="RESTRICT"), index=True)
    external_id: Mapped[str] = mapped_column(String(300))
    purchase_number: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    procurement_law: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(1500))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    customer_name: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    customer_inn: Mapped[str | None] = mapped_column(String(12), nullable=True)
    region_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    okpd2_codes: Mapped[list] = mapped_column(JSONB, default=list)
    initial_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="RUB")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    application_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="unknown")
    notice_url: Mapped[str] = mapped_column(String(2000))
    content_hash: Mapped[str] = mapped_column(String(64))
    raw_metadata: Mapped[dict] = mapped_column(JSONB, default=dict)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class ProcurementContract(Base):
    __tablename__ = "procurement_contracts"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_procurement_contract_source_external"),
        Index("ix_procurement_contract_customer_inn", "customer_inn"),
        Index("ix_procurement_contract_law_signed", "procurement_law", "signed_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("procurement_sources.id", ondelete="RESTRICT"), index=True)
    external_id: Mapped[str] = mapped_column(String(300))
    purchase_number: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    procurement_law: Mapped[str] = mapped_column(String(16))
    customer_name: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    customer_inn: Mapped[str | None] = mapped_column(String(12), nullable=True)
    supplier_inn: Mapped[str | None] = mapped_column(String(12), nullable=True)
    okpd2_codes: Mapped[list] = mapped_column(JSONB, default=list)
    contract_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    region_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    contract_url: Mapped[str] = mapped_column(String(2000))
    raw_metadata: Mapped[dict] = mapped_column(JSONB, default=dict)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProcurementSyncRun(Base):
    __tablename__ = "procurement_sync_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("procurement_sources.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(24))
    items_seen: Mapped[int] = mapped_column(Integer, default=0)
    items_created: Mapped[int] = mapped_column(Integer, default=0)
    items_updated: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
