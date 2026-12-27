from app.services.oktmo_import import parse_oktmo_csv


def test_parse_oktmo_csv_builds_municipality_rows_with_region_codes():
    payload = (
        "oktmo;municipality;region;odate_end\n"
        "45000000;Муниципальный округ Пресненский;Москва;\n"
        "40000000;Внутригородское муниципальное образование;Санкт-Петербург;\n"
    ).encode("utf-8")
    rows = parse_oktmo_csv(payload)
    assert rows == [
        {"code": "45000000", "name": "Муниципальный округ Пресненский", "region_code": "45", "region_name": "Москва"},
        {"code": "40000000", "name": "Внутригородское муниципальное образование", "region_code": "40", "region_name": "Санкт-Петербург"},
    ]


def test_parse_oktmo_csv_rejects_unrecognized_schema():
    payload = "wrong;columns\n1;2\n".encode("utf-8")
    try:
        parse_oktmo_csv(payload)
    except ValueError as exc:
        assert "обязательные столбцы" in str(exc)
    else:
        raise AssertionError("Expected a schema validation error")


def test_parse_oktmo_csv_skips_settlement_codes_and_expired_rows():
    payload = (
        "Код ОКТМО;Наименование муниципального образования;Субъект РФ;Дата окончания действия\n"
        "45000000;Муниципальный округ;Москва;\n"
        "45000000101;Населённый пункт;Москва;\n"
        "45000001;Упразднённое образование;Москва;01.01.2020\n"
    ).encode("utf-8")
    rows = parse_oktmo_csv(payload)
    assert rows == [{
        "code": "45000000",
        "name": "Муниципальный округ",
        "region_code": "45",
        "region_name": "Москва",
    }]


def test_parse_oktmo_csv_supports_cp1251_and_region_subject_long_header():
    payload = (
        "Код по ОКТМО;Наименование;Наименование субъекта Российской Федерации\n"
        "45000000;Муниципальный округ;Москва\n"
    ).encode("cp1251")
    rows = parse_oktmo_csv(payload)
    assert rows[0]["region_name"] == "Москва"
    assert rows[0]["code"] == "45000000"
