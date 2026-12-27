import uuid
from datetime import datetime
from sqlalchemy import Boolean, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base

class Business(Base):
    __tablename__ = "businesses"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    legal_form: Mapped[str] = mapped_column(String(24))
    display_name: Mapped[str] = mapped_column(String(250))
    country_code: Mapped[str] = mapped_column(String(2), default="RU", server_default="RU")
    region_territory_code: Mapped[str | None] = mapped_column(String(32), ForeignKey("territories.code", ondelete="SET NULL"), nullable=True)
    region_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    municipality_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    municipality: Mapped[str | None] = mapped_column(String(160), nullable=True)
    tax_regime: Mapped[str | None] = mapped_column(String(64), nullable=True)
    has_employees: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

class OkvedCode(Base):
    __tablename__ = "okved_codes"
    code: Mapped[str] = mapped_column(String(12), primary_key=True)
    name: Mapped[str] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

class BusinessOkved(Base):
    __tablename__ = "business_okved"
    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), primary_key=True)
    okved_code: Mapped[str] = mapped_column(String(12), ForeignKey("okved_codes.code"), primary_key=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)

class Region(Base):
    __tablename__ = "regions"
    code: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    parent_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
