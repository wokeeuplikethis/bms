import pytest
from app.services.okpd2_import import parse_okpd2_csv, _parent


def test_parse_okpd2_csv_cp1251_and_semicolon():
    raw = "Код;Наименование\n01.11;Культуры зерновые\n01.11.1;Пшеница".encode("cp1251")
    assert parse_okpd2_csv(raw) == [
        ("01.11", "Культуры зерновые"),
        ("01.11.1", "Пшеница"),
    ]


def test_parse_okpd2_csv_rejects_empty_or_unknown():
    with pytest.raises(ValueError):
        parse_okpd2_csv(b"")
    with pytest.raises(ValueError, match="не найдены"):
        parse_okpd2_csv(b"hello,world\n")


def test_parent_code_uses_hierarchical_prefix():
    assert _parent("01.11.11.111") == "01.11.11"
    assert _parent("01") is None


def test_parse_okpd2_xlsx_supplement():
    from io import BytesIO
    from openpyxl import Workbook
    from app.services.okpd2_import import parse_okpd2_xlsx

    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Код ОКПД2", "Наименование"])
    sheet.append(["01.11", "Культуры зерновые"])
    sheet.append(["01.11.1", "Пшеница"])
    buffer = BytesIO()
    workbook.save(buffer)
    assert parse_okpd2_xlsx(buffer.getvalue()) == [
        ("01.11", "Культуры зерновые"),
        ("01.11.1", "Пшеница"),
    ]
