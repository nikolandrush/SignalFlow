"""Early domain gate (spec section 3) — a separate mechanism from cascade
relevance (ADR-0009 in docs/DECISIONS.md). Two paths:

- Static: the source's `SourceDomain` associations (set by the operator via
  the Source Registry config, spec section 3 "задаётся конфигурацией
  источника") are copied onto the article as-is, using that association's
  own `determination_method`/`confidence` — an operator who tagged a source
  with a domain has already made that call for every article from it.
- Dynamic: if a source has no `SourceDomain` association at all, a cheap
  keyword-overlap rule decides per `Domain` whether the article passes
  (`determination_method=RULE`). This is deliberately NOT the cascade
  relevance engine (Phase 4/ADR-0010) — it is one cheap signal meant only
  to keep obvious noise out of the full pipeline before any expensive
  processing, not an auditable multi-signal decision.
"""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from signalflow.db.models.articles import Article, ArticleDomain
from signalflow.db.models.enums import DomainDeterminationMethod
from signalflow.db.models.sources import Source, SourceDomain
from signalflow.db.models.taxonomy import Domain


def score_domain_match(text: str, keywords: list[str]) -> float:
    """Pure function, no DB/IO: fraction of configured keywords present in
    `text` (case-insensitive, word-boundary match). Kept separate from the
    DB-touching orchestrator below so the matching rule itself is unit
    testable without a database (spec section 15 expects testable gate
    logic)."""
    if not keywords:
        return 0.0
    haystack = text.lower()
    hits = sum(1 for kw in keywords if re.search(r"\b" + re.escape(kw.lower()) + r"\b", haystack))
    return hits / len(keywords)


async def apply_domain_gate(
    session: AsyncSession, article: Article, source: Source
) -> list[ArticleDomain]:
    """Creates and adds (but does not commit) one ArticleDomain row per
    domain the gate actually considered. A domain with zero signal (no
    static association, zero keyword overlap) gets no row at all — absence
    of a row means "the gate did not associate this article with that
    domain", which is distinct from an explicit `passed=False`."""
    static_domains = (
        (await session.execute(select(SourceDomain).where(SourceDomain.source_id == source.id)))
        .scalars()
        .all()
    )

    results: list[ArticleDomain] = []
    if static_domains:
        for sd in static_domains:
            results.append(
                ArticleDomain(
                    article_id=article.id,
                    domain_id=sd.domain_id,
                    determination_method=sd.determination_method,
                    passed=True,
                    confidence=sd.confidence,
                )
            )
    else:
        domains = (await session.execute(select(Domain))).scalars().all()
        text = f"{article.title or ''}\n{article.content or ''}"
        for domain in domains:
            config = domain.config or {}
            keywords: list[str] = config.get("gate_keywords", [])
            if not keywords:
                continue
            min_ratio = float(config.get("gate_min_match_ratio", 0.0))
            score = score_domain_match(text, keywords)
            if score <= 0.0:
                continue
            results.append(
                ArticleDomain(
                    article_id=article.id,
                    domain_id=domain.id,
                    determination_method=DomainDeterminationMethod.RULE,
                    passed=score >= min_ratio,
                    confidence=score,
                )
            )

    session.add_all(results)
    return results
