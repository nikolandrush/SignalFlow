"""Publications, canonical-source resolution and multi-label associations.

Spec section 2.1 requires event time, publication time and ingestion time to
be stored separately, plus provenance (source URL, repost chain, link to the
primary publication). Spec section 6 requires multi-label topics and
multi-cluster membership via many-to-many, never a single topic_id/cluster_id
column.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from signalflow.db.base import Base, TimestampMixin
from signalflow.db.models.enums import DomainDeterminationMethod, ProcessingStatus


class CanonicalSource(TimestampMixin, Base):
    """A canonical URL / primary publication, resolved from one or more
    observed article URLs (spec section 5.1 canonical URL resolution)."""

    __tablename__ = "canonical_sources"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    canonical_url: Mapped[str] = mapped_column(String(2048), unique=True, nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    primary_article_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("articles.id", ondelete="SET NULL", use_alter=True)
    )


class Article(TimestampMixin, Base):
    """A single ingested publication ("Article/Publication" in spec section
    10)."""

    __tablename__ = "articles"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sources.id", ondelete="RESTRICT"), nullable=False
    )
    canonical_source_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("canonical_sources.id", ondelete="SET NULL")
    )
    reposted_from_article_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("articles.id", ondelete="SET NULL")
    )

    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    title: Mapped[str | None] = mapped_column(String(1024))
    content: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(8))

    # Three distinct timestamps (spec 2.1) — event time is often unknown.
    event_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    content_hash: Mapped[str | None] = mapped_column(String(128), index=True)
    simhash: Mapped[str | None] = mapped_column(String(128), index=True)

    processing_status: Mapped[ProcessingStatus] = mapped_column(
        Enum(ProcessingStatus, name="processing_status"),
        default=ProcessingStatus.PENDING,
        nullable=False,
    )

    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, default=dict, nullable=False)

    __table_args__ = (UniqueConstraint("source_id", "url", name="uq_article_source_url"),)


class ArticleDomain(TimestampMixin, Base):
    """Per-domain early domain-gate result (spec section 3).

    Phase 1 had put a single global `domain_determination_method`/
    `domain_gate_passed` pair directly on Article. Implementing the gate in
    Phase 3 exposed that this does not fit spec section 3's explicit
    requirement that "источник может быть связан с несколькими доменами" —
    a source (and therefore an article from it) can legitimately pass the
    gate for several domains at once, each via its own determination method
    and confidence. This many-to-many table replaces those two columns,
    mirroring the ArticleTopic/ArticleClusterMembership pattern used
    elsewhere for the same reason (see docs/DATA_MODEL.md amendments)."""

    __tablename__ = "article_domains"
    __table_args__ = (UniqueConstraint("article_id", "domain_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    article_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )
    domain_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("domains.id", ondelete="CASCADE"), nullable=False
    )
    determination_method: Mapped[DomainDeterminationMethod] = mapped_column(
        Enum(DomainDeterminationMethod, name="domain_determination_method", create_type=False),
        nullable=False,
    )
    passed: Mapped[bool] = mapped_column(nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float)


class ArticleTopic(TimestampMixin, Base):
    """Multi-label topic assignment for an article (spec section 6 — never
    a single topic_id column)."""

    __tablename__ = "article_topics"
    __table_args__ = (UniqueConstraint("article_id", "topic_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    article_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )
    topic_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("topics.id", ondelete="CASCADE"), nullable=False
    )
    confidence: Mapped[float | None] = mapped_column(Float)
    assigned_by: Mapped[str] = mapped_column(String(64), nullable=False)


class ArticleEntity(TimestampMixin, Base):
    """Entities extracted from an article via NER."""

    __tablename__ = "article_entities"
    __table_args__ = (UniqueConstraint("article_id", "entity_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    article_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )
    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), nullable=False
    )
    mention_count: Mapped[int] = mapped_column(default=1, nullable=False)
