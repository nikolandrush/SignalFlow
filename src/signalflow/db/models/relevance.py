"""Cascade relevance decisions (spec section 5).

A decision is always scoped to a (domain, topic) context — a NO for one
topic must not destroy relevance for another topic on the same article
(spec 5.2). History is preserved via `superseded_by_id` rather than
overwriting rows. Technical failures are recorded on `processing_status`
on the Article, never folded into HIGH_CONFIDENCE_NO here.
"""

from __future__ import annotations

import uuid

from sqlalchemy import CheckConstraint, Enum, Float, ForeignKey, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from signalflow.db.base import Base, TimestampMixin
from signalflow.db.models.enums import RelevanceDecisionGroup


class RelevanceDecision(TimestampMixin, Base):
    __tablename__ = "relevance_decisions"
    __table_args__ = (
        CheckConstraint(
            "domain_id IS NOT NULL OR topic_id IS NOT NULL",
            name="ck_relevance_decision_has_context",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    article_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE"), nullable=False
    )
    domain_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("domains.id", ondelete="SET NULL")
    )
    topic_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("topics.id", ondelete="SET NULL")
    )

    decision: Mapped[RelevanceDecisionGroup] = mapped_column(
        Enum(RelevanceDecisionGroup, name="relevance_decision_group"), nullable=False
    )
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    signals: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    rules_version: Mapped[str | None] = mapped_column(Text)
    model_version: Mapped[str | None] = mapped_column(Text)

    triage_llm_call_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("llm_calls.id", ondelete="SET NULL")
    )

    superseded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("relevance_decisions.id", ondelete="SET NULL")
    )
