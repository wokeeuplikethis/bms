from app.services.source_sync import parse_feed


def test_parse_rss_feed_and_preserve_document_link():
    payload = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><item>
      <title>Изменения налогового законодательства</title>
      <link>https://www.nalog.gov.ru/example/</link>
      <guid>news-123</guid>
      <pubDate>Sat, 26 Dec 2026 10:00:00 +0300</pubDate>
      <description>Официальная публикация ФНС</description>
    </item></channel></rss>""".encode("utf-8")
    items = parse_feed(payload)
    assert len(items) == 1
    assert items[0]["external_id"] == "news-123"
    assert items[0]["url"] == "https://www.nalog.gov.ru/example/"
    assert items[0]["published_at"].isoformat() == "2026-12-26T10:00:00+03:00"


def test_parse_atom_feed():
    payload = """<feed xmlns="http://www.w3.org/2005/Atom"><entry>
      <title>Актуальная информация</title>
      <id>tag:nalog.gov.ru,2026:item-1</id>
      <link href="https://www.nalog.gov.ru/item/1"/>
      <updated>2026-12-27T09:00:00Z</updated>
      <summary>Сводка</summary>
    </entry></feed>""".encode("utf-8")
    items = parse_feed(payload)
    assert len(items) == 1
    assert items[0]["external_id"] == "tag:nalog.gov.ru,2026:item-1"
    assert items[0]["published_at"].isoformat() == "2026-12-27T09:00:00+00:00"


def test_reject_empty_or_non_feed_response():
    import pytest
    with pytest.raises(ValueError):
        parse_feed(b"<html><body>blocked</body></html>")
    with pytest.raises(ValueError):
        parse_feed(b"<rss version='2.0'><channel /></rss>")


def test_reject_feed_entries_without_required_fields():
    import pytest
    payload = b"<rss version='2.0'><channel><item><title>Missing link and id</title></item></channel></rss>"
    with pytest.raises(ValueError, match="title/link/id"):
        parse_feed(payload)



def test_parse_vetis_html_listing():
    from app.services.source_sync import parse_vetis_listing

    html = """
    <html><body>
      <a href="/vetrf/news/48644.html">Россельхознадзор сообщает о новом порядке контроля жирового баланса в компоненте Меркурий</a>
      <a href="/vetrf/news/48644.html">Подробнее</a>
      <a href="https://example.com/elsewhere">Внешняя ссылка</a>
    </body></html>
    """
    items = parse_vetis_listing(html, "https://vetrf.ru/vetrf/news/")
    assert len(items) == 1
    assert items[0]["external_id"] == "https://vetrf.ru/vetrf/news/48644.html"
    assert "жирового баланса" in items[0]["title"]


def test_parse_vetis_article_extracts_date_and_text():
    from app.services.source_sync import parse_vetis_article

    html = """
    <html><body>
      <p>16 декабря 2026 г.</p>
      <h3>Новый порядок контроля жирового баланса</h3>
      <p>С 1 марта 2027 года модуль Меркурия будет переведен в запретительный режим.</p>
    </body></html>
    """
    result = parse_vetis_article(html)
    assert result["published_at"].isoformat() == "2026-12-16T00:00:00+03:00"
    assert "запретительный режим" in result["summary"]


def _dairy_applicability(title, summary):
    from types import SimpleNamespace
    from app.services.applicability import evaluate_document_applicability

    business = SimpleNamespace(
        legal_form="LEGAL_ENTITY",
        country_code="RU",
        region_territory_code="77",
        municipality_code=None,
        tax_regime="USN",
        has_employees=False,
    )
    document = SimpleNamespace(
        title=title,
        summary=summary,
        territory_level="federal",
        territory_code="RU",
        legal_forms=[],
        topics=[],
        procurement_law=None,
    )
    rule = SimpleNamespace(
        slug="dairy-veterinary",
        topic="ветеринарный контроль",
        conditions={"okved_prefixes": ["10.51", "10.52"]},
        include_terms=["меркур", "ветеринар", "описи животных", "дойных животных"],
        exclude_terms=["веста"],
        weight=80,
        explanation="Правило перенесено в справочник применимости.",
        is_active=True,
    )
    return evaluate_document_applicability(business, document, [rule], okved_codes=["10.51.3"])


def test_dairy_business_receives_vetis_merc_summary():
    result = _dairy_applicability(
        "Новый порядок контроля жирового баланса в компоненте Меркурий",
        "С 1 марта 2027 года вводится запретительный режим для производственных транзакций.",
    )
    assert result["status"] == "relevant"
    assert result["matched_rules"][0]["topic"] == "ветеринарный контроль"
    assert result["relevance_level"] == "high"


def test_unrelated_central_bank_news_is_not_shown_to_dairy_business():
    result = _dairy_applicability(
        "Информация о ценных бумагах, принимаемых в обеспечение по кредитам Банка России",
        "Официальное сообщение регулятора.",
    )
    assert result["status"] == "not_relevant"
    assert result["matched_rules"] == []


def test_dairy_feed_excludes_unrelated_vesta_laboratory_report():
    result = _dairy_applicability(
        "О ситуации с использованием компонента ВетИС «Веста» на конец ноября 2026 года",
        "Общая динамика внесения результатов лабораторных исследований.",
    )
    assert result["status"] == "not_relevant"


def test_dairy_feed_matches_documents_about_dairy_animal_records():
    result = _dairy_applicability(
        "О переходе на обязательное внесение описи животных в справку о здоровье дойных животных",
        "С 15 декабря 2026 года опись животных обязательна в компоненте Меркурий.",
    )
    assert result["status"] == "relevant"
    assert result["relevance_level"] == "high"
