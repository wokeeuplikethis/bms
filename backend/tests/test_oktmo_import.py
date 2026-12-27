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
        assert "не найдены" in str(exc)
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


def test_parse_rosstat_positional_oktmo_export():
    payload = (
        '"01";"000";"000";"000";"2";"1";"Муниципальные образования Алтайского края";;;"000";"0";14.06.2013;01.01.2014\n'
        '"01";"500";"000";"000";"6";"1";"Муниципальные округа Алтайского края";;;"493";"3";12.08.2021;01.01.2022\n'
        '"01";"512";"000";"000";"9";"1";"- Залесовский муниципальный округ";"с Залесово";;"493";"3";12.08.2021;01.01.2022\n'
        '"01";"512";"000";"101";"8";"2";"с Залесово";;;"493";"3";12.08.2021;01.01.2022\n'
        '"01";"601";"400";"000";"5";"1";"Сельские поселения Алейского муниципального района/";;;"493";"3";12.08.2021;01.01.2022\n'
        '"01";"601";"402";"000";"3";"1";"- Алейский сельсовет";"п Алейский";;"493";"3";12.08.2021;01.01.2022\n'
        '"71";"900";"000";"000";"9";"1";"Муниципальные округа, городские округа Ямало-Ненецкого автономного округа";;;"493";"3";12.08.2021;01.01.2022\n'
    ).encode("utf-8")
    rows = parse_oktmo_csv(payload)
    assert rows == [
        {
            "code": "01512000",
            "name": "Залесовский муниципальный округ",
            "region_code": "01",
            "region_name": "Алтайский край",
        },
        {
            "code": "01601402",
            "name": "Алейский сельсовет",
            "region_code": "01",
            "region_name": "Алтайский край",
        },
    ]


def test_rosstat_region_names_are_normalized_for_user_selection():
    from app.services.oktmo_import import _display_region_name

    assert _display_region_name("Алтайского края") == "Алтайский край"
    assert _display_region_name("Московской области") == "Московская область"
    assert _display_region_name("Республики Ингушетии") == "Республика Ингушетия"
    assert _display_region_name("города федерального значения Санкт-Петербурга") == "Санкт-Петербург"


def test_autonomous_okrugs_are_separated_from_parent_regions():
    payload = (
        '"11";"000";"000";"000";"2";"1";"Муниципальные образования Архангельской области"\n'
        '"11";"811";"000";"000";"9";"1";"Муниципальный район Заполярный район"\n'
        '"71";"000";"000";"000";"2";"1";"Муниципальные образования Тюменской области"\n'
        '"71";"829";"000";"000";"9";"1";"Ханты-Мансийский муниципальный район"\n'
        '"71";"933";"000";"000";"9";"1";"Муниципальный округ Красноселькупский район"\n'
    ).encode("utf-8")
    rows = parse_oktmo_csv(payload)
    by_code = {row["code"]: row for row in rows}
    assert by_code["11811000"]["region_code"] == "11100"
    assert by_code["11811000"]["region_name"] == "Ненецкий автономный округ"
    assert by_code["71829000"]["region_code"] == "71100"
    assert by_code["71829000"]["region_name"] == "Ханты-Мансийский автономный округ — Югра"
    assert by_code["71933000"]["region_code"] == "71140"
    assert by_code["71933000"]["region_name"] == "Ямало-Ненецкий автономный округ"
