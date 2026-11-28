"""Config-driven Source Registry (spec section 13: "универсальный Source
Registry"). Sources are declared as YAML data, not one module per source —
adapter mechanism, source group and static domain associations are all
configuration, loaded and upserted idempotently rather than coded per
source (pattern carried over from SPEKTR's `config/sources.yaml` idiom,
docs/SOURCE_INVENTORY.md: "adapt"-candidate)."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from signalflow.db.models.enums import DomainDeterminationMethod, SourceGroup
from signalflow.db.models.sources import Source, SourceDomain
from signalflow.db.models.taxonomy import Domain


class SourceDomainConfigEntry(BaseModel):
    domain_key: str
    determination_method: DomainDeterminationMethod = DomainDeterminationMethod.MANUAL
    confidence: float | None = None


class SourceConfigEntry(BaseModel):
    key: str
    name: str
    source_group: SourceGroup
    adapter: str
    endpoint: str | None = None
    is_active: bool = True
    adapter_config: dict = Field(default_factory=dict)
    domains: list[SourceDomainConfigEntry] = Field(default_factory=list)


def load_sources_config(path: Path) -> list[SourceConfigEntry]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return [SourceConfigEntry.model_validate(entry) for entry in raw.get("sources", [])]


async def sync_sources_to_db(session: AsyncSession, entries: list[SourceConfigEntry]) -> list[Source]:
    """Idempotent upsert by `Source.key` — safe to re-run on every deploy
    (spec section 4: "повторный запуск этапа не должен создавать дубли")."""
    synced: list[Source] = []
    for entry in entries:
        existing = (
            await session.execute(select(Source).where(Source.key == entry.key))
        ).scalar_one_or_none()

        config = dict(entry.adapter_config)
        config["adapter"] = entry.adapter

        if existing is None:
            source = Source(
                key=entry.key,
                name=entry.name,
                source_group=entry.source_group,
                endpoint=entry.endpoint,
                is_active=entry.is_active,
                config=config,
            )
            session.add(source)
        else:
            source = existing
            source.name = entry.name
            source.source_group = entry.source_group
            source.endpoint = entry.endpoint
            source.is_active = entry.is_active
            source.config = config
        await session.flush()

        for dom_entry in entry.domains:
            domain = (
                await session.execute(select(Domain).where(Domain.key == dom_entry.domain_key))
            ).scalar_one_or_none()
            if domain is None:
                raise ValueError(
                    f"Domain '{dom_entry.domain_key}' referenced by source '{entry.key}' "
                    "does not exist — create it before loading this source config"
                )
            existing_sd = (
                await session.execute(
                    select(SourceDomain).where(
                        SourceDomain.source_id == source.id,
                        SourceDomain.domain_id == domain.id,
                    )
                )
            ).scalar_one_or_none()
            if existing_sd is None:
                session.add(
                    SourceDomain(
                        source_id=source.id,
                        domain_id=domain.id,
                        determination_method=dom_entry.determination_method,
                        confidence=dom_entry.confidence,
                    )
                )
            else:
                existing_sd.determination_method = dom_entry.determination_method
                existing_sd.confidence = dom_entry.confidence

        synced.append(source)
    return synced
