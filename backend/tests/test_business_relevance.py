from app.services.business_relevance import match_business_document


def test_maykop_business_does_not_match_saint_petersburg_publication():
    assert match_business_document(
        "Изменения требований для Санкт-Петербурга",
        "Новые региональные правила города Санкт-Петербург.",
        [], None, "Майкоп",
    ) is None


def test_municipality_matches_only_when_named_in_publication():
    result = match_business_document(
        "Новые правила для Майкопа",
        "Изменения применяются на территории города Майкоп.",
        [], None, "Майкоп",
    )
    assert result is not None
    assert result["category"] == "Региональные требования"


def test_empty_municipality_does_not_create_regional_match():
    assert match_business_document(
        "Новости Санкт-Петербурга", "Региональные требования.", [], None, None,
    ) is None
