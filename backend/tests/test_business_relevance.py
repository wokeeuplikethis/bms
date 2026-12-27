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



def test_two_businesses_in_different_municipalities_do_not_share_regional_publications():
    maykop = match_business_document(
        "Региональные правила для Майкопа",
        "Порядок применяется на территории города Майкоп.",
        [], None, "Майкоп",
    )
    saint_petersburg = match_business_document(
        "Региональные правила Санкт-Петербурга",
        "Порядок применяется на территории Санкт-Петербург.",
        [], None, "Майкоп",
    )
    assert maykop is not None
    assert saint_petersburg is None


def test_saint_petersburg_business_does_not_match_maykop_publication():
    assert match_business_document(
        "Региональные правила для Майкопа",
        "Порядок применяется на территории города Майкоп.",
        [], None, "Санкт-Петербург",
    ) is None
