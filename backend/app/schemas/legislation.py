from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class LawSourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    slug: str
    name: str
    owner: str
    source_type: str
    content_class: str
    access_mode: str
    website_url: str
    default_territory_level: str = "unknown"
    default_territory_code: str | None = None
    is_enabled: bool
    polling_interval_minutes: int
    last_checked_at: datetime | None
    last_success_at: datetime | None
    last_error: str | None


class LegalDocumentResponse(BaseModel):
    id: str
    source_id: str
    source_name: str
    title: str
    summary: str | None
    document_url: str
    document_type: str
    legal_status: str
    published_at: datetime | None
    first_seen_at: datetime
    territory_level: str = "unknown"
    territory_code: str | None = None
    topics: list[str] = Field(default_factory=list)
    legal_forms: list[str] = Field(default_factory=list)
    procurement_law: str | None = None
    law_code: str | None = None


class SourceSyncResponse(BaseModel):
    results: list[dict]
