from pydantic import BaseModel, Field


class LegalChangeVerificationPayload(BaseModel):
    is_verified: bool
    verification_note: str | None = Field(default=None, max_length=2000)
