"""Adapter factory: `Source.config["adapter"]` selects the fetching
mechanism. Source group (official/aggregator/agent_network, spec section
2.1) is a separate, orthogonal classification — never implied by the
adapter type (see docs/ARCHITECTURE.md section 4)."""

from __future__ import annotations

from signalflow.db.models.sources import Source
from signalflow.ingestion.adapters.base import SourceAdapter
from signalflow.ingestion.adapters.rss import RSSAdapter
from signalflow.ingestion.adapters.telegram import TelegramHTMLAdapter


class UnknownAdapterError(ValueError):
    pass


def build_adapter(source: Source) -> SourceAdapter:
    config = source.config or {}
    adapter_type = config.get("adapter")

    if adapter_type == "rss":
        if not source.endpoint:
            raise ValueError(f"Source {source.key!r} has adapter=rss but no endpoint configured")
        return RSSAdapter(source.endpoint)

    if adapter_type == "telegram_html":
        channel = config.get("channel") or source.endpoint
        if not channel:
            raise ValueError(
                f"Source {source.key!r} has adapter=telegram_html but no channel/endpoint configured"
            )
        return TelegramHTMLAdapter(channel)

    raise UnknownAdapterError(f"Unknown adapter type {adapter_type!r} for source {source.key!r}")
