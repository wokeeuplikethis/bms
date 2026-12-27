from typing import Literal
from pydantic import BaseModel, Field


class LegalChangeVerificationPayload(BaseModel):
    decision: Literal["confirmed", "rejected"]
    review_note: str = Field(min_length=10, max_length=2000)
