"""Event clustering, multi-cluster membership, temporal links and cluster
change history (spec section 6)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, ForeignKey, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from signalflow.db.base import Base, TimestampMixin
from signalflow.db.models.enums import ClusterRelationType


class EventCluster(TimestampMixin, Base):
    __tablename__ = "event_clusters"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    domain_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("domains.id", ondelete="RESTRICT"), nullable=False
    )
    summary: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(default="open", nullable=False)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, default=dict, nullable=False)


class ArticleClusterMembership(TimestampMixin, Base):
    """Many-to-many: an article may belong to several clusters (spec 6)."""

    __tablename__ = "article_cluster_memberships"
    __table_args__ = (UniqueConstraint("article_id", "cluster_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    article_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )
    cluster_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("event_clusters.id", ondelete="CASCADE"), nullable=False
    )
    membership_score: Mapped[float | None] = mapped_column(Float)
    # Component similarity breakdown behind membership_score, e.g.
    # {"embedding": .., "entity": .., "topic": ..} per the configurable
    # weighted baseline in spec section 6.
    score_breakdown: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)


class ClusterRelation(TimestampMixin, Base):
    """Temporal/cross-day links between clusters, including merge/split
    candidates (spec 6)."""

    __tablename__ = "cluster_relations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    from_cluster_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("event_clusters.id", ondelete="CASCADE"), nullable=False
    )
    to_cluster_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("event_clusters.id", ondelete="CASCADE"), nullable=False
    )
    relation_type: Mapped[ClusterRelationType] = mapped_column(
        Enum(ClusterRelationType, name="cluster_relation_type"), nullable=False
    )
    confidence: Mapped[float | None] = mapped_column(Float)
    reason: Mapped[str | None] = mapped_column(Text)


class ClusterHistory(TimestampMixin, Base):
    """Audit trail of cluster changes (merge/split/relabel/membership edits),
    required by spec section 6 ("сохранения истории изменений кластера")."""

    __tablename__ = "cluster_history"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    cluster_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("event_clusters.id", ondelete="CASCADE"), nullable=False
    )
    change_type: Mapped[str] = mapped_column(nullable=False)
    before_snapshot: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    after_snapshot: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    triggered_by: Mapped[str | None] = mapped_column(Text)
