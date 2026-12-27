from app.services.okved_import import parse_okved_csv


def test_parse_rosstat_three_column_catalog():
    raw = (
        '"A";" ";"СЕЛЬСКОЕ ХОЗЯЙСТВО"\r\n'
        '"A";"01";"Растениеводство и животноводство"\r\n'
        '"A";"01.1";"Выращивание однолетних культур"\r\n'
        '"A";"01.11.11";"Выращивание пшеницы"\r\n'
    ).encode("utf-8-sig")
    assert parse_okved_csv(raw) == [
        ("01", "Растениеводство и животноводство"),
        ("01.1", "Выращивание однолетних культур"),
        ("01.11.11", "Выращивание пшеницы"),
    ]


def test_parse_catalog_with_named_columns():
    raw = 'Код;Наименование\n62.01;Разработка компьютерного программного обеспечения\n'.encode()
    assert parse_okved_csv(raw) == [
        ("62.01", "Разработка компьютерного программного обеспечения")
    ]
