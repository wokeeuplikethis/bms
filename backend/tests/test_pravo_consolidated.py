from app.services.legal_text import split_legal_text
from app.services.pravo_consolidated import (
    build_official_search_query,
    map_official_status,
    parse_official_law_html,
    select_official_redactions,
)


def test_official_html_parser_preserves_article_and_part_boundaries():
    html = """<!DOCTYPE html>
    <html><head><style>.H { font-weight: bold; }</style></head>
    <body>
      <p class="H">Статья 1. Предмет регулирования</p>
      <p>1. Первый пункт закона.</p>
      <p>2. Второй пункт закона.</p>
      <p class="H">Статья 2. Основные понятия</p>
      <p>Настоящий закон устанавливает основные понятия. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. Дополнительное положение закона. </p>
    </body></html>"""
    text = parse_official_law_html(html)
    chunks = split_legal_text(text)

    assert "Статья 1. Предмет регулирования" in text
    assert [item["section_path"] for item in chunks] == [
        "article:1:part:1",
        "article:1:part:2",
        "article:2",
    ]


def test_official_redaction_selector_keeps_current_and_complete_future_editions():
    redactions = [
        {
            "redid": 10, "reddate": "20261216", "redstatus": "актуальная",
            "actual": True, "redofficial": True, "redcompleted": True,
            "contentcomplete": True, "hascontent": True,
        },
        {
            "redid": 11, "reddate": "20270101", "redstatus": "не вступившая",
            "actual": False, "redofficial": True, "redcompleted": True,
            "contentcomplete": True, "hascontent": True,
        },
        {
            "redid": 12, "reddate": "20270401", "redstatus": "не вступившая",
            "actual": False, "redofficial": True, "redcompleted": False,
            "contentcomplete": False, "hascontent": False,
        },
        {
            "redid": 9, "reddate": "20250101", "redstatus": "недействующая",
            "actual": False, "redofficial": True, "redcompleted": True,
            "contentcomplete": True, "hascontent": True,
        },
    ]

    selected = select_official_redactions(redactions)
    assert [item["redid"] for item in selected] == [10, 11]


def test_official_status_mapping_distinguishes_future_and_repealed_acts():
    assert map_official_status("Действует с изменениями") == "in_force"
    assert map_official_status("Не вступил в силу") == "not_yet_in_force"
    assert map_official_status("Утратил силу") == "repealed"
    assert map_official_status("Неизвестный статус") == "unverified"


def test_official_search_query_is_restricted_to_federal_laws_and_number():
    query = build_official_search_query("44-ФЗ")
    assert query[0]["AttrId"] == 4
    assert query[0]["IDParams"] == [{"Id": 107, "Param": 0}]
    assert query[1] == {"AttrId": 6, "AttrMode": 1, "Words": ["44-ФЗ"]}
    assert query[2]["Words"][0] == 100



def test_target_document_is_selected_by_official_document_number_not_title(monkeypatch):
    from app.services import pravo_consolidated as adapter

    monkeypatch.setattr(
        adapter,
        "_get_json",
        lambda client, path, params: {
            "docs": [
                {"docpass0number": "223-ФЗ", "docnames": "Заголовок не содержит номер закона", "docstate": "Действует"}
            ]
        },
    )
    result = adapter._find_target_document(object(), {"number": "223-ФЗ", "law_code": "223_fz"})
    assert result["docpass0number"] == "223-ФЗ"


def test_target_document_does_not_match_by_title_when_official_number_differs(monkeypatch):
    import pytest
    from app.services import pravo_consolidated as adapter

    monkeypatch.setattr(
        adapter,
        "_get_json",
        lambda client, path, params: {
            "docs": [
                {"docpass0number": "44-ФЗ", "docnames": "223-ФЗ О закупках товаров", "docstate": "Действует"}
            ]
        },
    )
    with pytest.raises(ValueError):
        adapter._find_target_document(object(), {"number": "223-ФЗ", "law_code": "223_fz"})
