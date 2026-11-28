from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest

from signalflow.ingestion.adapters.base import FetchWindow
from signalflow.ingestion.adapters.telegram import TelegramFetchError, TelegramHTMLAdapter

SAMPLE_HTML = """
<html><body>
<div class="tgme_widget_message" data-post="example_channel/101">
  <div class="tgme_widget_message_text">First post text</div>
  <a class="tgme_widget_message_date" href="https://t.me/example_channel/101">
    <time datetime="2024-01-01T10:00:00+00:00">10:00</time>
  </a>
</div>
<div class="tgme_widget_message" data-post="example_channel/102">
  <div class="tgme_widget_message_text">Second post text</div>
  <a class="tgme_widget_message_date" href="https://t.me/example_channel/102">
    <time datetime="2024-01-02T10:00:00+00:00">10:00</time>
  </a>
</div>
</body></html>
"""


def _client_returning(html: str) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=html)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_fetch_parses_messages():
    client = _client_returning(SAMPLE_HTML)
    adapter = TelegramHTMLAdapter("example_channel", http_client=client)

    items = await adapter.fetch(FetchWindow())

    assert len(items) == 2
    assert items[0].url == "https://t.me/example_channel/101"
    assert items[0].text == "First post text"
    assert items[0].published_at == datetime(2024, 1, 1, 10, 0, tzinfo=UTC)
    assert items[0].metadata["channel"] == "example_channel"


@pytest.mark.parametrize(
    "raw_channel",
    ["example_channel", "@example_channel", "https://t.me/example_channel", "t.me/s/example_channel"],
)
async def test_channel_name_normalization(raw_channel: str):
    client = _client_returning(SAMPLE_HTML)
    adapter = TelegramHTMLAdapter(raw_channel, http_client=client)

    items = await adapter.fetch(FetchWindow())

    assert len(items) == 2


async def test_fetch_applies_since_window():
    client = _client_returning(SAMPLE_HTML)
    adapter = TelegramHTMLAdapter("example_channel", http_client=client)

    items = await adapter.fetch(FetchWindow(since=datetime(2024, 1, 2, tzinfo=UTC)))

    assert len(items) == 1
    assert items[0].url.endswith("/102")


async def test_fetch_applies_limit():
    client = _client_returning(SAMPLE_HTML)
    adapter = TelegramHTMLAdapter("example_channel", http_client=client)

    items = await adapter.fetch(FetchWindow(limit=1))

    assert len(items) == 1


async def test_http_error_raises_telegram_fetch_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, text="not found")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter = TelegramHTMLAdapter("missing_channel", http_client=client)

    with pytest.raises(TelegramFetchError) as exc_info:
        await adapter.fetch(FetchWindow())
    assert exc_info.value.status_code == 404
