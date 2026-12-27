from types import SimpleNamespace

from app.services.applicability import classify_document_topics, evaluate_document_applicability


def business(**overrides):
    values = {
        "legal_form": "LEGAL_ENTITY",
        "country_code": "RU",
        "region_territory_code": "77",
        "municipality_code": "77000000",
        "tax_regime": "USN",
        "has_employees": False,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def document(**overrides):
    values = {
        "title": "Изменение правил маркировки товаров",
        "summary": "Новые требования к маркировке продукции.",
        "territory_level": "federal",
        "territory_code": "RU",
        "legal_forms": [],
        "topics": [],
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def rule(**overrides):
    values = {
        "slug": "marking",
        "topic": "маркировка",
        "conditions": {"tax_regimes": ["USN"]},
        "include_terms": ["маркировк"],
        "exclude_terms": [],
        "weight": 70,
        "explanation": "Правило применимо к налоговому режиму из профиля.",
        "is_active": True,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_federal_document_is_not_restricted_by_business_region():
    result = evaluate_document_applicability(
        business(region_territory_code="01"),
        document(territory_level="federal", territory_code="RU"),
        [rule()],
    )
    assert result["status"] == "relevant"


def test_regional_document_matches_only_same_region_code():
    matching = evaluate_document_applicability(
        business(region_territory_code="77"),
        document(territory_level="region", territory_code="77"),
        [rule()],
    )
    other = evaluate_document_applicability(
        business(region_territory_code="01"),
        document(territory_level="region", territory_code="77"),
        [rule()],
    )
    assert matching["status"] == "relevant"
    assert other["status"] == "not_relevant"


def test_municipal_document_requires_exact_municipality_code():
    result = evaluate_document_applicability(
        business(municipality_code=None),
        document(territory_level="municipality", territory_code="77000000"),
        [rule()],
    )
    assert result["status"] == "insufficient_data"
    assert "муниципальное образование бизнеса" in result["missing_fields"]


def test_unknown_document_territory_is_never_assumed_to_match():
    result = evaluate_document_applicability(
        business(),
        document(territory_level="unknown", territory_code=None),
        [rule()],
    )
    assert result["status"] == "insufficient_data"
    assert "территория документа" in result["missing_fields"]


def test_missing_profile_value_is_not_treated_as_match_or_rejection():
    result = evaluate_document_applicability(
        business(tax_regime=None),
        document(),
        [rule()],
    )
    assert result["status"] == "insufficient_data"
    assert "налоговый режим" in result["missing_fields"]


def test_procurement_rule_requires_explicit_planning_or_participation():
    procurement_rule = rule(
        conditions={"procurement_participation": ["planning", "participating"]},
        include_terms=["44-фз"],
    )
    result = evaluate_document_applicability(
        business(),
        document(title="Изменения 44-ФЗ"),
        [procurement_rule],
        procurement_profile=SimpleNamespace(
            procurement_law="44_fz",
            participation_status="not_participating",
            okpd2_codes=["01.11"],
        ),
    )
    assert result["status"] == "not_relevant"


def test_procurement_rule_matches_planned_participation():
    procurement_rule = rule(
        conditions={"procurement_participation": ["planning", "participating"]},
        include_terms=["44-фз"],
    )
    result = evaluate_document_applicability(
        business(),
        document(title="Изменения 44-ФЗ"),
        [procurement_rule],
        procurement_profile=SimpleNamespace(
            procurement_law="44_fz",
            participation_status="planning",
            okpd2_codes=["01.11"],
        ),
    )
    assert result["status"] == "relevant"



def test_document_for_unselected_procurement_law_is_excluded():
    procurement_rule = rule(
        conditions={"procurement_participation": ["planning", "participating"]},
        include_terms=["закупк"],
    )
    result = evaluate_document_applicability(
        business(),
        document(title="Изменения правил закупки", procurement_law="223_fz"),
        [procurement_rule],
        procurement_profile=SimpleNamespace(
            procurement_law="44_fz",
            participation_status="planning",
            okpd2_codes=["01.11"],
        ),
    )
    assert result["status"] == "not_relevant"



def test_unknown_procurement_participation_is_insufficient_data_not_a_match():
    procurement_rule = rule(
        conditions={"procurement_participation": ["planning", "participating"]},
        include_terms=["44-фз"],
    )
    result = evaluate_document_applicability(
        business(),
        document(title="Изменения 44-ФЗ"),
        [procurement_rule],
        procurement_profile=SimpleNamespace(
            procurement_law="44_fz",
            participation_status="unknown",
            okpd2_codes=[],
        ),
    )
    assert result["status"] == "insufficient_data"
    assert result["matched_rules"] == []
    assert "участие в закупках" in result["missing_fields"]



def test_procurement_law_document_with_unknown_participation_is_insufficient():
    result = evaluate_document_applicability(
        business(),
        document(title="Изменения 44-ФЗ", law_code="44_fz"),
        [rule()],
        procurement_profile=SimpleNamespace(
            procurement_law="44_fz",
            participation_status="unknown",
            okpd2_codes=[],
        ),
    )
    assert result["status"] == "insufficient_data"
    assert result["matched_rules"] == []
    assert "участие в закупках" in result["missing_fields"]


def test_procurement_law_document_is_excluded_for_nonparticipants():
    result = evaluate_document_applicability(
        business(),
        document(title="Изменения 44-ФЗ", law_code="44_fz"),
        [rule()],
        procurement_profile=SimpleNamespace(
            procurement_law="44_fz",
            participation_status="not_participating",
            okpd2_codes=[],
        ),
    )
    assert result["status"] == "not_relevant"
    assert result["matched_rules"] == []


def test_procurement_law_document_is_excluded_when_other_law_is_selected():
    result = evaluate_document_applicability(
        business(),
        document(title="Изменения 223-ФЗ", law_code="223_fz"),
        [rule()],
        procurement_profile=SimpleNamespace(
            procurement_law="44_fz",
            participation_status="planning",
            okpd2_codes=[],
        ),
    )
    assert result["status"] == "not_relevant"
    assert result["matched_rules"] == []



def test_applicability_result_explains_matched_profile_traits():
    result = evaluate_document_applicability(
        business(tax_regime="USN"),
        document(),
        [rule()],
    )
    assert result["status"] == "relevant"
    assert {"field": "налоговый режим", "values": ["USN"]} in result["matched_traits"]



def test_document_legal_form_filter_requires_profile_data_before_excluding():
    result = evaluate_document_applicability(
        business(legal_form=None),
        document(legal_forms=["LEGAL_ENTITY"]),
        [rule()],
    )
    assert result["status"] == "insufficient_data"
    assert "организационно-правовая форма" in result["missing_fields"]



def test_matched_traits_include_only_okved_codes_matching_the_rule_prefix():
    result = evaluate_document_applicability(
        business(),
        document(),
        [rule(conditions={"okved_prefixes": ["10.5"]})],
        okved_codes=["10.51", "62.01"],
    )
    assert result["status"] == "relevant"
    assert {"field": "ОКВЭД", "values": ["10.51"]} in result["matched_traits"]



def test_unrelated_document_does_not_inherit_missing_profile_fields():
    tax_rule = rule(
        conditions={"tax_regimes": ["USN"]},
        include_terms=["налог", "налогообложен"],
    )
    result = evaluate_document_applicability(
        business(tax_regime=None),
        document(title="Новые правила дорожного движения", summary="Требования к дорожной инфраструктуре."),
        [tax_rule],
    )
    assert result["status"] == "not_relevant"
    assert result["missing_fields"] == []


def test_relevant_document_with_missing_required_profile_field_needs_clarification():
    tax_rule = rule(
        conditions={"tax_regimes": ["USN"]},
        include_terms=["налог", "налогообложен"],
    )
    result = evaluate_document_applicability(
        business(tax_regime=None),
        document(title="Изменения в налогообложении организаций"),
        [tax_rule],
    )
    assert result["status"] == "insufficient_data"
    assert "налоговый режим" in result["missing_fields"]


def test_sector_rule_matches_by_okved_prefix_and_document_topic():
    sector_rule = rule(
        slug="sector-construction",
        topic="строительство и эксплуатация объектов",
        conditions={"okved_prefixes": ["41", "42", "43"]},
        include_terms=["строительств", "градостроительн"],
        explanation="Правило для строительной деятельности.",
    )
    result = evaluate_document_applicability(
        business(),
        document(title="Изменения в требованиях к строительству"),
        [sector_rule],
        okved_codes=["41.20", "62.01"],
    )
    assert result["status"] == "relevant"
    assert {"field": "ОКВЭД", "values": ["41.20"]} in result["matched_traits"]



def test_document_topics_are_classified_from_curated_rule_terms():
    rules = [
        rule(
            slug="veterinary",
            topic="ветеринарный контроль",
            include_terms=["ветеринар", "меркур"],
        ),
        rule(
            slug="dairy",
            topic="молочная продукция",
            include_terms=["молочн"],
        ),
    ]
    topics = classify_document_topics(
        "Обновление компонента «Меркурий»",
        "Россельхознадзор информирует о ветеринарном контроле оборота молочной продукции.",
        rules,
    )
    assert topics == ["ветеринарный контроль", "молочная продукция"]


def test_document_topic_classifier_respects_rule_exclusions():
    veterinary_rule = rule(
        slug="veterinary",
        topic="ветеринарный контроль",
        include_terms=["ветеринар", "меркур"],
        exclude_terms=["веста"],
    )
    topics = classify_document_topics(
        "Обновление компонента «Меркурий»",
        "Публикация содержит упоминание ветеринарной лаборатории Веста.",
        [veterinary_rule],
    )
    assert topics == []



def test_municipal_document_matches_only_the_exact_municipality_code():
    matching = evaluate_document_applicability(
        business(municipality_code="77000000"),
        document(territory_level="municipality", territory_code="77000000"),
        [rule()],
    )
    other = evaluate_document_applicability(
        business(municipality_code="77001000"),
        document(territory_level="municipality", territory_code="77000000"),
        [rule()],
    )
    assert matching["status"] == "relevant"
    assert other["status"] == "not_relevant"


def test_procurement_law_rule_also_requires_explicit_participation():
    procurement_rule = rule(
        conditions={"procurement_laws": ["44_fz"]},
        include_terms=["закупк"],
    )
    unknown = evaluate_document_applicability(
        business(),
        document(title="Изменения правил закупки"),
        [procurement_rule],
        procurement_profile=SimpleNamespace(
            procurement_law="44_fz",
            participation_status="unknown",
            okpd2_codes=[],
        ),
    )
    not_participating = evaluate_document_applicability(
        business(),
        document(title="Изменения правил закупки"),
        [procurement_rule],
        procurement_profile=SimpleNamespace(
            procurement_law="44_fz",
            participation_status="not_participating",
            okpd2_codes=[],
        ),
    )
    assert unknown["status"] == "insufficient_data"
    assert "участие в закупках" in unknown["missing_fields"]
    assert not_participating["status"] == "not_relevant"


def test_positive_match_carries_rule_version_explanation_and_profile_evidence():
    result = evaluate_document_applicability(
        business(tax_regime="USN"),
        document(),
        [rule(version=3)],
    )
    assert result["status"] == "relevant"
    assert result["matched_rules"][0]["version"] == 3
    assert result["matched_rules"][0]["explanation"]
    assert result["matched_rules"][0]["matched_terms"]
    assert result["matched_rules"][0]["matched_conditions"]


def test_extractive_industry_is_not_misclassified_as_manufacturing():
    manufacturing_rule = rule(
        slug="sector-manufacturing",
        topic="производство и промышленная безопасность",
        conditions={"okved_prefixes": ["10", "11", "12"]},
        include_terms=["производител"],
    )
    result = evaluate_document_applicability(
        business(),
        document(title="Новые требования к производителям продукции"),
        [manufacturing_rule],
        okved_codes=["06.10"],
    )
    assert result["status"] == "not_relevant"
    assert result["matched_rules"] == []


def test_extractive_activity_matches_its_own_rule():
    extractive_rule = rule(
        slug="sector-extractive",
        topic="добыча полезных ископаемых и недропользование",
        conditions={"okved_prefixes": ["05", "06", "07", "08", "09"]},
        include_terms=["добыч", "нефтегаз", "месторожд"],
        weight=75,
    )
    result = evaluate_document_applicability(
        business(),
        document(title="Изменения требований к добыче нефти и газа"),
        [extractive_rule],
        okved_codes=["06.10"],
    )
    assert result["status"] == "relevant"
    assert result["matched_rules"][0]["slug"] == "sector-extractive"


def test_financial_market_licensing_registry_is_not_a_generic_business_signal():
    generic_licensing = rule(
        slug="business-licensing",
        topic="лицензирование и разрешительная деятельность",
        conditions={},
        include_terms=["лицензий"],
        exclude_terms=["лицензий бирж", "клиринговой деятельности", "торговых систем"],
    )
    financial_rule = rule(
        slug="sector-financial-market",
        topic="финансовый рынок и лицензии финансовых организаций",
        conditions={"okved_prefixes": ["64", "65", "66"]},
        include_terms=["клиринговой деятельности"],
        weight=75,
    )
    document_item = document(title="Реестр лицензий на осуществление клиринговой деятельности")
    unrelated = evaluate_document_applicability(
        business(),
        document_item,
        [generic_licensing, financial_rule],
        okved_codes=["47.11"],
    )
    relevant = evaluate_document_applicability(
        business(),
        document_item,
        [generic_licensing, financial_rule],
        okved_codes=["66.19"],
    )
    assert unrelated["status"] == "not_relevant"
    assert unrelated["matched_rules"] == []
    assert relevant["status"] == "relevant"
    assert [item["slug"] for item in relevant["matched_rules"]] == ["sector-financial-market"]
