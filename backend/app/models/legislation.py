import uuid
from datetime import datetime
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base


class LawSource(Base):
    __tablename__ = "law_sources"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(250))
    owner: Mapped[str] = mapped_column(String(160))
    source_type: Mapped[str] = mapped_column(String(32), default="website")
    content_class: Mapped[str] = mapped_column(String(40), default="informational")
    access_mode: Mapped[str] = mapped_column(String(32), default="manual")
    website_url: Mapped[str] = mapped_column(String(1000))
    feed_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    allowed_host: Mapped[str | None] = mapped_column(String(255), nullable=True)
    default_territory_level: Mapped[str] = mapped_column(String(20), default="unknown", server_default="unknown")
    default_territory_code: Mapped[str | None] = mapped_column(String(32), ForeignKey("territories.code", ondelete="SET NULL"), nullable=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    polling_interval_minutes: Mapped[int] = mapped_column(Integer, default=360)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class LegalDocument(Base):
    __tablename__ = "legal_documents"
    __table_args__ = (UniqueConstraint("source_id", "external_id", name="uq_legal_document_source_external"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("law_sources.id", ondelete="RESTRICT"), index=True)
    external_id: Mapped[str] = mapped_column(String(1200))
    title: Mapped[str] = mapped_column(String(1000))
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    document_url: Mapped[str] = mapped_column(String(2000))
    document_type: Mapped[str] = mapped_column(String(40), default="official_news")
    legal_status: Mapped[str] = mapped_column(String(40), default="informational")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64))
    raw_metadata: Mapped[dict] = mapped_column(JSONB, default=dict)
    territory_level: Mapped[str] = mapped_column(String(20), default="unknown", server_default="unknown")
    territory_code: Mapped[str | None] = mapped_column(String(32), ForeignKey("territories.code", ondelete="SET NULL"), nullable=True)
    topics: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    legal_forms: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    procurement_law: Mapped[str | None] = mapped_column(String(16), nullable=True)
    law_code: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SourceSyncRun(Base):
    __tablename__ = "source_sync_runs"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("law_sources.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(24))
    items_seen: Mapped[int] = mapped_column(Integer, default=0)
    items_created: Mapped[int] = mapped_column(Integer, default=0)
    items_updated: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
