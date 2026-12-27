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
