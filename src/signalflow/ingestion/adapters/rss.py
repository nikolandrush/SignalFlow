"""RSS/Atom adapter.

Adapted from SPEKTR's `src/parsers/rss_parser.py` (docs/SOURCE_INVENTORY.md
did not review this module in Phase 0 — read directly here in Phase 3 per
spec section 18: "не копируй код без проверки его зависимостей и тестов").
The retry-on-403-with-browser-headers behavior and content cleanup via
BeautifulSoup are carried over as a working, previously-exercised pattern;
rewritten against SignalFlow's `SourceAdapter` contract rather than
SPEKTR's `SourceConfig`/`RawParsedItem` types.
"""

from __future__ import annotations

from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree as ET

import httpx
from bs4 import BeautifulSoup

from signalflow.ingestion.adapters.base import FetchWindow, RawItem

ATOM_NS = "{http://www.w3.org/2005/Atom}"
CONTENT_NS = "{http://purl.org/rss/1.0/modules/content/}"

_ACCEPT = "application/atom+xml, application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.1"
_DEFAULT_HEADERS = {
    "Accept": _ACCEPT,
    "User-Agent": "signalflow-rss-adapter/1.0",
}
_BROWSER_HEADERS = {
    "Accept": _ACCEPT,
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36"
    ),
}


class RSSFetchError(RuntimeError):
    def __init__(self, *, kind: str, url: str, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.kind = kind
        self.url = url
        self.status_code = status_code


def _text_content(value: str | None) -> str | None:
    if not value:
        return None
    text = BeautifulSoup(value, "html.parser").get_text(" ", strip=True)
    return text or None


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    candidate = value.strip()
    if not candidate:
        return None
    try:
        parsed = parsedate_to_datetime(candidate)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    except (TypeError, ValueError):
        pass
    try:
        iso_candidate = candidate[:-1] + "+00:00" if candidate.endswith("Z") else candidate
        parsed = datetime.fromisoformat(iso_candidate)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    except ValueError:
        return None


class RSSAdapter:
    def __init__(
        self,
        feed_url: str,
        *,
        http_client: httpx.AsyncClient | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._feed_url = feed_url
        self._client = http_client
        self._timeout = timeout

    async def fetch(self, window: FetchWindow) -> list[RawItem]:
        xml_text = await self._fetch_feed_text()
        items = self._parse_feed_xml(xml_text)
        if window.since is not None:
            items = [i for i in items if i.published_at is None or i.published_at >= window.since]
        if window.limit is not None:
            items = items[: window.limit]
        return items

    async def _fetch_feed_text(self) -> str:
        client = self._client or httpx.AsyncClient(follow_redirects=True, timeout=self._timeout)
        owns_client = self._client is None
        try:
            response = await client.get(self._feed_url, headers=_DEFAULT_HEADERS)
            if response.status_code == 403:
                response = await client.get(self._feed_url, headers=_BROWSER_HEADERS)
            response.raise_for_status()
            return response.text
        except httpx.HTTPStatusError as exc:
            raise RSSFetchError(
                kind=f"http_{exc.response.status_code}",
                url=self._feed_url,
                message=str(exc),
                status_code=exc.response.status_code,
            ) from exc
        except httpx.RequestError as exc:
            raise RSSFetchError(kind="network_error", url=self._feed_url, message=str(exc)) from exc
        finally:
            if owns_client:
                await client.aclose()

    def _parse_feed_xml(self, xml_text: str) -> list[RawItem]:
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError as exc:
            raise RSSFetchError(kind="parse_error", url=self._feed_url, message=str(exc)) from exc

        entries = root.findall(".//item") or root.findall(f".//{ATOM_NS}entry")
        items: list[RawItem] = []
        for entry in entries:
            title = entry.findtext("title") or entry.findtext(f"{ATOM_NS}title")
            link = entry.findtext("link")
            if not link:
                atom_link = entry.find(f"{ATOM_NS}link")
                if atom_link is not None:
                    link = atom_link.attrib.get("href")
            if not link:
                continue  # an item without a resolvable URL cannot be deduped/stored

            description = (
                entry.findtext("description")
                or entry.findtext(f"{CONTENT_NS}encoded")
                or entry.findtext(f"{ATOM_NS}summary")
                or entry.findtext(f"{ATOM_NS}content")
            )
            raw_published = (
                entry.findtext("pubDate")
                or entry.findtext("published")
                or entry.findtext(f"{ATOM_NS}published")
                or entry.findtext("updated")
                or entry.findtext(f"{ATOM_NS}updated")
            )

            items.append(
                RawItem(
                    url=link.strip(),
                    title=title.strip() if title else None,
                    text=_text_content(description),
                    raw_html=description,
                    published_at=_parse_datetime(raw_published),
                    metadata={"feed_url": self._feed_url},
                )
            )
        return items
