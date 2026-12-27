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
