from unittest.mock import Mock

import pytest

from app.services.okved_import import import_okved_rows, parse_okved_csv


def test_parse_rosstat_three_column_catalog():
    raw = (
        '"A";" ";"СЕЛЬСКОЕ ХОЗЯЙСТВО"\\r\\n'
        '"A";"01";"Растениеводство и животноводство"\\r\\n'
        '"A";"01.1";"Выращивание однолетних культур"\\r\\n'
        '"A";"01.11.11";"Выращивание пшеницы"\\r\\n'
    ).encode("utf-8-sig")
    assert parse_okved_csv(raw) == [
        ("01", "Растениеводство и животноводство"),
        ("01.1", "Выращивание однолетних культур"),
        ("01.11.11", "Выращивание пшеницы"),
    ]


def test_parse_catalog_with_named_columns():
    raw = "Код;Наименование\\n62.01;Разработка компьютерного программного обеспечения\\n".encode()
    assert parse_okved_csv(raw) == [
        ("62.01", "Разработка компьютерного программного обеспечения")
    ]


def test_import_marks_missing_codes_inactive_and_preserves_links():
    db = Mock()
    before = Mock()
    before.scalar.return_value = 7
    inactive_update = Mock()
    inactive_update.filter.return_value.update.return_value = 2
    after = Mock()
    after.scalar.return_value = 7
    db.query.side_effect = [before, inactive_update, after]
    db.execute.return_value.rowcount = 2

    imported = import_okved_rows(db, [("62.01", "Разработка ПО")])

    assert imported == 1
    assert inactive_update.filter.return_value.update.called
    values = inactive_update.filter.return_value.update.call_args.args[0]
    assert values
    assert db.commit.called
    assert not db.rollback.called


def test_import_rolls_back_if_business_link_count_changes():
    db = Mock()
    before = Mock()
    before.scalar.return_value = 7
    inactive_update = Mock()
    after = Mock()
    after.scalar.return_value = 6
    db.query.side_effect = [before, inactive_update, after]

    with pytest.raises(RuntimeError, match="Количество связей"):
        import_okved_rows(db, [("62.01", "Разработка ПО")])

    assert db.rollback.called
    assert not db.commit.called


def test_import_rejects_empty_or_duplicate_catalog():
    db = Mock()
    with pytest.raises(ValueError, match="пуст"):
        import_okved_rows(db, [])
    with pytest.raises(ValueError, match="повторяющиеся"):
        import_okved_rows(db, [("62.01", "A"), ("62.01", "B")])
    assert not db.query.called
