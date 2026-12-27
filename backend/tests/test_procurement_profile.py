import pytest
from pydantic import ValidationError

from app.schemas.procurement import ProcurementProfilePayload


def test_procurement_profile_defaults_to_both_laws():
    profile = ProcurementProfilePayload()
    assert profile.procurement_law == "both"
    assert profile.okpd2_codes == []
    assert profile.min_amount is None
    assert profile.max_amount is None


def test_procurement_profile_normalizes_okpd2_codes():
    profile = ProcurementProfilePayload(
        okpd2_codes=[" 10.51.11 ", "10.51.40"],
        procurement_law="44_fz",
        min_amount="10000",
        max_amount="500000",
        experience_years=3,
    )
    assert profile.okpd2_codes == ["10.51.11", "10.51.40"]
    assert profile.procurement_law == "44_fz"
    assert profile.min_amount == 10000
    assert profile.max_amount == 500000


def test_procurement_profile_rejects_duplicate_okpd2_codes():
    with pytest.raises(ValidationError, match="не должны повторяться"):
        ProcurementProfilePayload(okpd2_codes=["10.51.11", "10.51.11"])


def test_procurement_profile_rejects_inverted_amount_range():
    with pytest.raises(ValidationError, match="Минимальная сумма"):
        ProcurementProfilePayload(min_amount=500000, max_amount=100000)


def test_procurement_profile_rejects_invalid_experience():
    with pytest.raises(ValidationError):
        ProcurementProfilePayload(experience_years=81)
