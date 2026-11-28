"""Scheduled deep analysis: runs, individual LLM calls, scenarios, forecasts
and reports (spec sections 7, 8.2, 9). Every run is versioned and tied to a
concrete input snapshot, model versions and prompt versions (spec 7.2 last
paragraph)."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, ForeignKey, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from signalflow.db.base import Base, TimestampMixin
from signalflow.db.models.enums import AnalysisRunStatus, AnalysisRunType, ModelProfile


class AnalysisRun(TimestampMixin, Base):
    __tablename__ = "analysis_runs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    run_type: Mapped[AnalysisRunType] = mapped_column(
        Enum(AnalysisRunType, name="analysis_run_type"), nullable=False
    )
    status: Mapped[AnalysisRunStatus] = mapped_column(
        Enum(AnalysisRunStatus, name="analysis_run_status"),
        default=AnalysisRunStatus.RUNNING,
        nullable=False,
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Reference to the frozen analytical snapshot handed to the large LLM
    # (cluster ids, representative articles, etc.) — not the raw article
    # firehose (spec 7.1).
    input_snapshot_ref: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    model_versions: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    prompt_versions: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    config_version: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)


class LLMCall(TimestampMixin, Base):
    """Every individual LLM invocation (triage or scheduled), for caching,
    diagnostics and cost tracking (spec sections 5.3, 12, 14)."""

    __tablename__ = "llm_calls"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    analysis_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="SET NULL")
    )
    model_profile: Mapped[ModelProfile] = mapped_column(
        Enum(ModelProfile, name="model_profile"), nullable=False
    )
    model_id: Mapped[str] = mapped_column(Text, nullable=False)
    prompt_version: Mapped[str | None] = mapped_column(Text)
    # Cache key material per spec 12: model + version + prompt + input context.
    cache_key: Mapped[str | None] = mapped_column(Text, index=True)
    input_ref: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    output_ref: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    token_usage: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(default="ok", nullable=False)
    error: Mapped[str | None] = mapped_column(Text)


class Scenario(TimestampMixin, Base):
    __tablename__ = "scenarios"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    analysis_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="CASCADE"), nullable=False
    )
    cluster_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("event_clusters.id", ondelete="SET NULL")
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    premises: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    claims: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    # Filled in by the scenario-criticism step (spec 7.2 item 6).
    plausibility_score: Mapped[float | None] = mapped_column(Float)
    criticism: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)


class Forecast(TimestampMixin, Base):
    __tablename__ = "forecasts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    scenario_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scenarios.id", ondelete="CASCADE"), nullable=False
    )
    analysis_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="CASCADE"), nullable=False
    )
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    probability: Mapped[float | None] = mapped_column(Float)
    rationale: Mapped[str | None] = mapped_column(Text)


class AnalyticalReport(TimestampMixin, Base):
    __tablename__ = "analytical_reports"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    analysis_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="CASCADE"), nullable=False
    )
    report_type: Mapped[str] = mapped_column(nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
