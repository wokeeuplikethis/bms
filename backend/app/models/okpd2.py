import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Okpd2Code(Base):
    __tablename__ = "okpd2_codes"

    code: Mapped[str] = mapped_column(String(24), primary_key=True)
    name: Mapped[str] = mapped_column(String(1000), nullable=False)
    parent_code: Mapped[str | None] = mapped_column(
        String(24), ForeignKey("okpd2_codes.code", ondelete="SET NULL"), nullable=True, index=True
    )
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_version: Mapped[str | None] = mapped_column(String(160), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Okpd2CatalogMeta(Base):
    __tablename__ = "okpd2_catalog_meta"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    source_name: Mapped[str] = mapped_column(String(160), nullable=False, default="Росстат")
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    source_version: Mapped[str | None] = mapped_column(String(160), nullable=True)
    source_updated: Mapped[date | None] = mapped_column(Date, nullable=True)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    records: Mapped[int] = mapped_column(Integer, nullable=False)
