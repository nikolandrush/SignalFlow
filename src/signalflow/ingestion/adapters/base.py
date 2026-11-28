"""Adapter contract for pulling raw items from a configured source.

Fetching mechanism (RSS, Telegram HTML mirror, ...) is independent of a
source's trust category. The same adapter type can back an official,
aggregator or agent-network Source (spec section 2.1) — which group a
Source belongs to is operator-assigned data (Source.source_group), never
implied by which adapter fetches it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol


@dataclass(slots=True)
class FetchWindow:
    """Optional bounds for one fetch call. An adapter without time-bounded
    pagination may simply ignore `since` beyond filtering its own results."""

    since: datetime | None = None
    limit: int | None = None


@dataclass(slots=True)
class RawItem:
    """One fetched item, before normalization (spec section 4, pipeline
    stage 2) — intentionally minimal and adapter-agnostic."""

    url: str
    title: str | None
    text: str | None
    raw_html: str | None
    published_at: datetime | None
    metadata: dict = field(default_factory=dict)


class SourceAdapter(Protocol):
    async def fetch(self, window: FetchWindow) -> list[RawItem]: ...
