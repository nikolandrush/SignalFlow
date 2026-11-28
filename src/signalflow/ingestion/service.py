"""Pipeline stage 1: source ingestion + domain filtering (spec section 4
item 1, docs/PIPELINE.md stage 1). Fetches via the source's adapter,
upserts articles idempotently on (source_id, url), and runs the early
domain gate for each newly-created article."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from signalflow.db.models.articles import Article
from signalflow.db.models.sources import Source, SourceObservation
from signalflow.ingestion.adapters.base import FetchWindow, SourceAdapter
from signalflow.ingestion.domain_gate import apply_domain_gate


async def ingest_source(
    session: AsyncSession,
    source: Source,
    adapter: SourceAdapter,
    *,
    window: FetchWindow | None = None,
) -> list[Article]:
    """Returns only the Article rows actually created by this call — a
    re-fetch of an already-ingested URL is a no-op (idempotency guard via
    `uq_article_source_url`, spec section 4: "повторный запуск этапа не
    должен создавать дубли")."""
    items = await adapter.fetch(window or FetchWindow())
    created: list[Article] = []

    for item in items:
        existing = (
            await session.execute(
                select(Article).where(Article.source_id == source.id, Article.url == item.url)
            )
        ).scalar_one_or_none()
        if existing is not None:
            continue

        ingested_at = datetime.now(UTC)
        article = Article(
            source_id=source.id,
            url=item.url,
            title=item.title,
            content=item.text,
            published_at=item.published_at,
            ingested_at=ingested_at,
            metadata_=item.metadata,
        )
        session.add(article)
        await session.flush()  # need article.id for the domain gate + observation below

        await apply_domain_gate(session, article, source)

        if item.published_at is not None:
            latency_seconds = (ingested_at - item.published_at).total_seconds()
            session.add(
                SourceObservation(
                    source_id=source.id,
                    article_id=article.id,
                    observation_type="ingestion_latency_seconds",
                    value=latency_seconds,
                )
            )

        created.append(article)

    return created
