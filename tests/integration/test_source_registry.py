from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import select

from signalflow.db.models.enums import SourceGroup
from signalflow.db.models.sources import Source, SourceDomain
from signalflow.db.models.taxonomy import Domain
from signalflow.ingestion.config_loader import load_sources_config, sync_sources_to_db

pytestmark = pytest.mark.integration

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_load_sources_config_parses_example_file():
    entries = load_sources_config(REPO_ROOT / "config" / "sources.yaml")

    assert len(entries) == 3
    by_key = {e.key: e for e in entries}
    assert by_key["example-official-rss"].source_group == SourceGroup.OFFICIAL
    assert by_key["example-official-rss"].adapter == "rss"
    assert by_key["example-aggregator-telegram"].domains == []
    assert by_key["example-agent-network-telegram"].domains[0].domain_key == "political"


async def test_sync_sources_to_db_is_idempotent(db_session):
    db_session.add(Domain(key="economy", name="Economy"))
    db_session.add(Domain(key="political", name="Political"))
    await db_session.flush()

    entries = load_sources_config(REPO_ROOT / "config" / "sources.yaml")

    first = await sync_sources_to_db(db_session, entries)
    await db_session.commit()
    assert len(first) == 3

    second = await sync_sources_to_db(db_session, entries)
    await db_session.commit()
    assert len(second) == 3

    all_sources = (await db_session.execute(select(Source))).scalars().all()
    assert len(all_sources) == 3  # re-running did not duplicate rows

    official = (
        await db_session.execute(select(Source).where(Source.key == "example-official-rss"))
    ).scalar_one()
    source_domains = (
        await db_session.execute(select(SourceDomain).where(SourceDomain.source_id == official.id))
    ).scalars().all()
    assert len(source_domains) == 1  # not duplicated on the second sync either
