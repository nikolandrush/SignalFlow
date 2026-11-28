from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from signalflow.db.models.articles import Article, ArticleDomain
from signalflow.db.models.enums import DomainDeterminationMethod, SourceGroup
from signalflow.db.models.sources import Source, SourceDomain, SourceObservation
from signalflow.db.models.taxonomy import Domain
from signalflow.ingestion.adapters.base import FetchWindow, RawItem
from signalflow.ingestion.service import ingest_source

pytestmark = pytest.mark.integration


class _FakeAdapter:
    def __init__(self, items: list[RawItem]) -> None:
        self._items = items

    async def fetch(self, window: FetchWindow) -> list[RawItem]:
        return self._items


async def _make_source(db_session, *, key: str, source_group: SourceGroup) -> Source:
    source = Source(key=key, name=key, source_group=source_group, config={"adapter": "rss"})
    db_session.add(source)
    await db_session.flush()
    return source


async def _make_domain(db_session, *, key: str, gate_keywords: list[str] | None = None) -> Domain:
    config = {"gate_keywords": gate_keywords} if gate_keywords is not None else {}
    domain = Domain(key=key, name=key, config=config)
    db_session.add(domain)
    await db_session.flush()
    return domain


async def test_ingest_source_creates_articles_with_static_domain_gate(db_session):
    source = await _make_source(db_session, key="official-test", source_group=SourceGroup.OFFICIAL)
    domain = await _make_domain(db_session, key="economy-test")
    db_session.add(
        SourceDomain(
            source_id=source.id,
            domain_id=domain.id,
            determination_method=DomainDeterminationMethod.MANUAL,
            confidence=1.0,
        )
    )
    await db_session.flush()

    item = RawItem(
        url="https://example.org/a1",
        title="Central bank raises rates",
        text="The central bank raised interest rates today.",
        raw_html=None,
        published_at=datetime(2024, 1, 1, tzinfo=UTC),
    )
    adapter = _FakeAdapter([item])

    created = await ingest_source(db_session, source, adapter)
    await db_session.commit()

    assert len(created) == 1
    article = created[0]
    assert article.url == "https://example.org/a1"

    article_domains = (
        await db_session.execute(select(ArticleDomain).where(ArticleDomain.article_id == article.id))
    ).scalars().all()
    assert len(article_domains) == 1
    assert article_domains[0].domain_id == domain.id
    assert article_domains[0].passed is True
    assert article_domains[0].determination_method == DomainDeterminationMethod.MANUAL

    observations = (
        await db_session.execute(
            select(SourceObservation).where(SourceObservation.article_id == article.id)
        )
    ).scalars().all()
    assert len(observations) == 1
    assert observations[0].observation_type == "ingestion_latency_seconds"
    assert observations[0].value is not None and observations[0].value >= 0


async def test_ingest_source_runs_dynamic_gate_when_no_static_mapping(db_session):
    source = await _make_source(db_session, key="aggregator-test", source_group=SourceGroup.AGGREGATOR)
    matching_domain = await _make_domain(
        db_session, key="economy-dyn", gate_keywords=["bank", "inflation"]
    )
    other_domain = await _make_domain(db_session, key="sports-dyn", gate_keywords=["football", "match"])

    item = RawItem(
        url="https://example.org/a2",
        title="Bank raises rates",
        text="The central bank raised interest rates amid inflation.",
        raw_html=None,
        published_at=None,
    )
    adapter = _FakeAdapter([item])

    created = await ingest_source(db_session, source, adapter)
    await db_session.commit()

    article = created[0]
    article_domains = (
        await db_session.execute(select(ArticleDomain).where(ArticleDomain.article_id == article.id))
    ).scalars().all()

    matched = {ad.domain_id: ad for ad in article_domains}
    assert matching_domain.id in matched
    assert matched[matching_domain.id].passed is True
    assert matched[matching_domain.id].determination_method == DomainDeterminationMethod.RULE
    # the sports domain has zero keyword overlap -> no row at all, not a
    # stored "passed=False" (see ingestion/domain_gate.py docstring)
    assert other_domain.id not in matched

    # no published_at -> no latency observation created
    observations = (
        await db_session.execute(
            select(SourceObservation).where(SourceObservation.article_id == article.id)
        )
    ).scalars().all()
    assert observations == []


async def test_ingest_source_is_idempotent_on_rerun(db_session):
    source = await _make_source(db_session, key="idempotent-test", source_group=SourceGroup.OFFICIAL)
    item = RawItem(
        url="https://example.org/a3",
        title="Some article",
        text="Some content",
        raw_html=None,
        published_at=None,
    )
    adapter = _FakeAdapter([item])

    first_run = await ingest_source(db_session, source, adapter)
    await db_session.commit()
    assert len(first_run) == 1

    second_run = await ingest_source(db_session, source, adapter)
    await db_session.commit()
    assert second_run == []  # already ingested — no duplicate created

    all_articles = (
        await db_session.execute(select(Article).where(Article.source_id == source.id))
    ).scalars().all()
    assert len(all_articles) == 1
