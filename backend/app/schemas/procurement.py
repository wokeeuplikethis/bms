from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


ProcurementLaw = Literal["44_fz", "223_fz", "both"]
ProcurementParticipation = Literal["unknown", "not_participating", "planning", "participating"]


class ProcurementProfilePayload(BaseModel):
    okpd2_codes: list[str] = Field(default_factory=list, max_length=50)
    procurement_law: ProcurementLaw = "both"
    participation_status: ProcurementParticipation = "unknown"
    min_amount: Decimal | None = Field(default=None, ge=0, le=9999999999999)
    max_amount: Decimal | None = Field(default=None, ge=0, le=9999999999999)
    experience_years: int | None = Field(default=None, ge=0, le=80)

    @model_validator(mode="after")
    def validate_profile(self):
        normalized = [code.strip() for code in self.okpd2_codes]
        if any(not code or len(code) > 24 for code in normalized):
            raise ValueError("Каждый код ОКПД2 должен содержать от 1 до 24 символов")
        if len(set(normalized)) != len(normalized):
            raise ValueError("Коды ОКПД2 не должны повторяться")
        if self.min_amount is not None and self.max_amount is not None and self.min_amount > self.max_amount:
            raise ValueError("Минимальная сумма не может превышать максимальную")
        self.okpd2_codes = normalized
        return self


class ProcurementProfileResponse(ProcurementProfilePayload):
    business_id: UUID
