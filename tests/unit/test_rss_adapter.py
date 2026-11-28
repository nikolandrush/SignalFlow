from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest

from signalflow.ingestion.adapters.base import FetchWindow
from signalflow.ingestion.adapters.rss import RSSAdapter, RSSFetchError

SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Example feed</title>
    <item>
      <title>First item</title>
      <link>https://example.org/articles/1</link>
      <description>&lt;p&gt;Hello &lt;b&gt;world&lt;/b&gt;&lt;/p&gt;</description>
      <pubDate>Mon, 01 Jan 2024 10:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Second item</title>
      <link>https://example.org/articles/2</link>
      <description>No html here</description>
      <pubDate>Tue, 02 Jan 2024 10:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""


def _client_returning(text: str, *, first_status: int = 200) -> httpx.AsyncClient:
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1 and first_status != 200:
            return httpx.Response(first_status, text="forbidden")
        return httpx.Response(200, text=text, headers={"content-type": "application/rss+xml"})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_fetch_parses_items_and_cleans_html():
    client = _client_returning(SAMPLE_RSS)
    adapter = RSSAdapter("https://example.org/feed.xml", http_client=client)

    items = await adapter.fetch(FetchWindow())

    assert len(items) == 2
    assert items[0].url == "https://example.org/articles/1"
    assert items[0].title == "First item"
    assert items[0].text == "Hello world"  # HTML stripped
    assert items[0].published_at == datetime(2024, 1, 1, 10, 0, tzinfo=UTC)


async def test_fetch_retries_with_browser_headers_on_403():
    client = _client_returning(SAMPLE_RSS, first_status=403)
    adapter = RSSAdapter("https://example.org/feed.xml", http_client=client)

    items = await adapter.fetch(FetchWindow())

    assert len(items) == 2


async def test_fetch_applies_since_window():
    client = _client_returning(SAMPLE_RSS)
    adapter = RSSAdapter("https://example.org/feed.xml", http_client=client)

    items = await adapter.fetch(FetchWindow(since=datetime(2024, 1, 2, tzinfo=UTC)))

    assert len(items) == 1
    assert items[0].url == "https://example.org/articles/2"


async def test_fetch_applies_limit():
    client = _client_returning(SAMPLE_RSS)
    adapter = RSSAdapter("https://example.org/feed.xml", http_client=client)

    items = await adapter.fetch(FetchWindow(limit=1))

    assert len(items) == 1


async def test_invalid_xml_raises_rss_fetch_error():
    client = _client_returning("not xml at all")
    adapter = RSSAdapter("https://example.org/feed.xml", http_client=client)

    with pytest.raises(RSSFetchError):
        await adapter.fetch(FetchWindow())


async def test_persistent_403_raises_rss_fetch_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, text="forbidden")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter = RSSAdapter("https://example.org/feed.xml", http_client=client)

    with pytest.raises(RSSFetchError) as exc_info:
        await adapter.fetch(FetchWindow())
    assert exc_info.value.status_code == 403
