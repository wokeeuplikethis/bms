from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field, model_validator

LegalForm = Literal["IP", "LEGAL_ENTITY"]

class BusinessCreate(BaseModel):
    legal_form: LegalForm
    display_name: str = Field(min_length=2, max_length=250)
    region_code: str | None = Field(default=None, max_length=16)
    region_territory_code: str | None = Field(default=None, max_length=32)
    municipality_code: str | None = Field(default=None, max_length=32)
    municipality: str | None = Field(default=None, max_length=160)
    tax_regime: str | None = Field(default=None, max_length=64)
    has_employees: bool | None = None

class BusinessUpdate(BaseModel):
    legal_form: LegalForm | None = None
    display_name: str | None = Field(default=None, min_length=2, max_length=250)
    region_code: str | None = Field(default=None, max_length=16)
    region_territory_code: str | None = Field(default=None, max_length=32)
    municipality_code: str | None = Field(default=None, max_length=32)
    municipality: str | None = Field(default=None, max_length=160)
    tax_regime: str | None = Field(default=None, max_length=64)
    has_employees: bool | None = None

class BusinessResponse(BaseModel):
    id: UUID
    legal_form: LegalForm
    display_name: str
    region_code: str | None
    region_territory_code: str | None
    country_code: str
    municipality_code: str | None
    municipality: str | None
    tax_regime: str | None
    has_employees: bool | None
    model_config = {"from_attributes": True}

class OkvedSearchResult(BaseModel):
    code: str
    name: str
    model_config = {"from_attributes": True}

class BusinessOkvedItem(BaseModel):
    code: str
    name: str
    is_primary: bool

class BusinessOkvedUpdate(BaseModel):
    codes: list[str] = Field(max_length=100)

    @model_validator(mode="after")
    def unique_codes(self):
        normalized = [code.strip() for code in self.codes]
        if any(not code for code in normalized):
            raise ValueError("Код ОКВЭД не может быть пустым")
        if len(set(normalized)) != len(normalized):
            raise ValueError("Коды ОКВЭД не должны повторяться")
        self.codes = normalized
        return self
