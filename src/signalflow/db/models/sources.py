"""Source registry.

Spec section 2.1 forbids collapsing source trust into a single trust_score:
source_reliability, information_latency and independent_corroboration are
tracked as distinct fields on SourceProfile, and are allowed to change over
time (hence the separate, timestamped profile row rather than fields on
Source itself).

Spec section 3 requires that a source may be associated with several domains
and that the domain-determination method is recorded — hence the
SourceDomain association table instead of a single domain_id on Source.
"""

from __future__ import annotations

import uuid

from sqlalchemy import Enum, Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from signalflow.db.base import Base, TimestampMixin
from signalflow.db.models.enums import DomainDeterminationMethod, SourceGroup


class Source(TimestampMixin, Base):
    """One of the three mandatory operational source groups (official /
    aggregator+Telegram / agent network). GDELT/MediaCloud are intentionally
    NOT modeled here — they are historical-context sources (spec 2.2),
    handled separately from the operational source registry."""

    __tablename__ = "sources"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Stable config-driven identity (matches Domain.key/Topic.key), so the
    # Source Registry config loader (ingestion/config_loader.py) can upsert
    # idempotently instead of duplicating rows on every reload.
    key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_group: Mapped[SourceGroup] = mapped_column(
        Enum(SourceGroup, name="source_group"), nullable=False
    )
    endpoint: Mapped[str | None] = mapped_column(String(1024))
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    config: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)


class SourceDomain(TimestampMixin, Base):
    """Many-to-many: a source may be tied to several domains (spec section
    3). Records how the domain association was determined."""

    __tablename__ = "source_domains"
    __table_args__ = (UniqueConstraint("source_id", "domain_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    domain_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("domains.id", ondelete="CASCADE"), nullable=False
    )
    determination_method: Mapped[DomainDeterminationMethod] = mapped_column(
        Enum(DomainDeterminationMethod, name="domain_determination_method"),
        nullable=False,
    )
    confidence: Mapped[float | None] = mapped_column(Float)


class SourceProfile(TimestampMixin, Base):
    """Time-stamped reliability snapshot for a source. A new row is written
    whenever the profile is recomputed, preserving history rather than
    overwriting in place."""

    __tablename__ = "source_profiles"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    source_reliability: Mapped[float] = mapped_column(Float, nullable=False)
    information_latency_seconds: Mapped[float | None] = mapped_column(Float)
    independent_corroboration_rate: Mapped[float | None] = mapped_column(Float)
    sample_size: Mapped[int] = mapped_column(default=0, nullable=False)
    notes: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)


class SourceObservation(TimestampMixin, Base):
    """A single observed data point feeding the reliability profile, e.g. one
    measured latency/corroboration instance tied to a specific article."""

    __tablename__ = "source_observations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    article_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("articles.id", ondelete="SET NULL")
    )
    observation_type: Mapped[str] = mapped_column(String(64), nullable=False)
    value: Mapped[float | None] = mapped_column(Float)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
