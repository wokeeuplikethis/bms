from app.services.legal_text import diff_legal_sections, split_legal_text


def test_split_legal_text_by_articles_and_parts():
    source = """ФЕДЕРАЛЬНЫЙ ЗАКОН
Статья 1. Предмет регулирования
1. Первый пункт статьи.
2. Второй пункт статьи.
Статья 2. Основные понятия
Настоящий закон использует следующие понятия.
"""
    chunks = split_legal_text(source)
    assert [item["section_path"] for item in chunks] == [
        "article:1:part:1",
        "article:1:part:2",
        "article:2",
    ]
    assert chunks[0]["article_number"] == "1"
    assert chunks[1]["part_number"] == "2"
    assert "Основные понятия" in chunks[2]["heading"]


def test_split_legal_text_without_article_headings_returns_document_chunk():
    chunks = split_legal_text("Текст документа без распознанной структуры")
    assert len(chunks) == 1
    assert chunks[0]["section_path"] == "document:body"


def test_diff_legal_sections_detects_added_removed_and_amended_parts():
    old = [
        {"section_path": "article:1:part:1", "content": "Старый текст"},
        {"section_path": "article:1:part:2", "content": "Пункт будет отменён"},
    ]
    new = [
        {"section_path": "article:1:part:1", "content": "Новый текст"},
        {"section_path": "article:1:part:3", "content": "Новый пункт"},
    ]
    changes = diff_legal_sections(old, new)
    by_type = {change["change_type"]: change for change in changes}
    assert set(by_type) == {"added", "repealed", "amended"}
    assert by_type["added"]["section_path"] == "article:1:part:3"
    assert by_type["repealed"]["section_path"] == "article:1:part:2"
    assert by_type["amended"]["before_text"] == "Старый текст"
    assert by_type["amended"]["after_text"] == "Новый текст"



def test_split_preserves_repeated_article_part_paths_without_unique_key_collision():
    text = """Статья 31. Испытание
1. Первый пункт.
11. Первый подпункт.
Статья 31. Испытание повторно
1. Второй пункт.
11. Второй подпункт."""
    chunks = split_legal_text(text)
    paths = [item["section_path"] for item in chunks]
    assert len(paths) == len(set(paths))
    assert "article:31:part:11" in paths
    assert "article:31:part:11:occurrence:2" in paths



def test_diff_legal_sections_recognizes_renumbered_fragment_as_moved():
    before = "Заказчик размещает извещение о закупке в единой информационной системе и обеспечивает свободный доступ участников к документации в установленном порядке."
    after = "Заказчик размещает извещение о закупке в единой информационной системе и обеспечивает свободный доступ участников к документации в установленном порядке."
    changes = diff_legal_sections(
        [{"section_path": "article:12:part:4", "content": before}],
        [{"section_path": "article:13:part:2", "content": after}],
    )
    assert len(changes) == 1
    assert changes[0]["change_type"] == "moved"
    assert changes[0]["previous_section_path"] == "article:12:part:4"
    assert changes[0]["section_path"] == "article:13:part:2"
