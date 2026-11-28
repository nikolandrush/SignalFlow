"""Telegram public-mirror adapter (`t.me/s/<channel>` HTML, no auth).

v1 scope — an honest limitation, not a silently assumed capability: this
only implements the *fallback* HTML-mirror path of SPEKTR's
`src/parsers/telegram_parser.py` (not reviewed in the Phase 0 inventory —
read directly here, spec section 18). That module's primary path uses an
authenticated Telethon session (API app id/hash + a logged-in session
file). Neither exists in this environment, and spec section 18 forbids
assuming credentials/data that aren't actually there. The public mirror
only exposes the channel's ~20 most recent posts with no pagination, which
is adequate for an operational feed polled on an interval, but NOT for
historical backfill — do not use it for that.
"""

from __future__ import annotations

import re
from datetime import datetime

import httpx
from bs4 import BeautifulSoup

from signalflow.ingestion.adapters.base import FetchWindow, RawItem


class TelegramFetchError(RuntimeError):
    def __init__(self, *, url: str, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.url = url
        self.status_code = status_code


def _channel_from_url_or_name(value: str) -> str:
    v = re.sub(r"^https?://", "", value.strip(), flags=re.IGNORECASE)
    v = v.removeprefix("t.me/").removeprefix("s/")
    return v.lstrip("@/").strip("/")


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    candidate = value.strip()
    if candidate.endswith("Z"):
        candidate = candidate[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(candidate)
    except ValueError:
        return None


class TelegramHTMLAdapter:
    def __init__(
        self,
        channel: str,
        *,
        http_client: httpx.AsyncClient | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._channel = _channel_from_url_or_name(channel)
        self._client = http_client
        self._timeout = timeout

    async def fetch(self, window: FetchWindow) -> list[RawItem]:
        url = f"https://t.me/s/{self._channel}"
        client = self._client or httpx.AsyncClient(follow_redirects=True, timeout=self._timeout)
        owns_client = self._client is None
        try:
            response = await client.get(url)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise TelegramFetchError(
                url=url, message=str(exc), status_code=exc.response.status_code
            ) from exc
        except httpx.RequestError as exc:
            raise TelegramFetchError(url=url, message=str(exc)) from exc
        finally:
            if owns_client:
                await client.aclose()

        soup = BeautifulSoup(response.text, "html.parser")
        items: list[RawItem] = []
        for node in soup.select("div.tgme_widget_message"):
            text_node = node.select_one("div.tgme_widget_message_text")
            if text_node is None:
                continue
            text = text_node.get_text("\n", strip=True)
            if not text:
                continue

            link_node = node.select_one("a.tgme_widget_message_date")
            href = link_node.get("href") if link_node else None
            time_node = link_node.select_one("time") if link_node else None
            raw_datetime = time_node.get("datetime") if time_node else None
            published_at = _parse_dt(raw_datetime if isinstance(raw_datetime, str) else None)
            if window.since is not None and published_at is not None and published_at < window.since:
                continue

            items.append(
                RawItem(
                    url=str(href) if href else url,
                    title=text.splitlines()[0][:180] if text else None,
                    text=text,
                    raw_html=str(text_node),
                    published_at=published_at,
                    metadata={"channel": self._channel, "fetch_method": "html_mirror"},
                )
            )
            if window.limit is not None and len(items) >= window.limit:
                break
        return items
