"""Shared enums for ORM models.

Kept as plain str enums (not hardcoded business logic) so thresholds/behavior
driven by these values stay configurable elsewhere (spec sections 2.1, 5.2, 3).
"""

from __future__ import annotations

import enum


class SourceGroup(enum.StrEnum):
    """The three mandatory operational source groups (spec 2.1)."""

    OFFICIAL = "official"
    AGGREGATOR = "aggregator"  # news aggregators & Telegram channels
    AGENT_NETWORK = "agent_network"


class DomainDeterminationMethod(enum.StrEnum):
    """How a domain was assigned to a source or article (spec section 3)."""

    MANUAL = "manual"
    SOURCE_PROFILE = "source_profile"
    RULE = "rule"
    MODEL = "model"


class RelevanceDecisionGroup(enum.StrEnum):
    """The exactly-three cascade decision groups (spec section 5.2)."""

    HIGH_CONFIDENCE_YES = "high_confidence_yes"
    HIGH_CONFIDENCE_NO = "high_confidence_no"
    GRAY_ZONE = "gray_zone"


class ProcessingStatus(enum.StrEnum):
    """Operational status of a processing step — distinct from relevance
    decision groups. A technical failure (e.g. embedding service down) is
    never mapped onto HIGH_CONFIDENCE_NO (spec 5.2)."""

    OK = "ok"
    ERROR = "error"
    PENDING = "pending"


class ClusterRelationType(enum.StrEnum):
    CONTINUATION = "continuation"
    MERGE_CANDIDATE = "merge_candidate"
    SPLIT_CANDIDATE = "split_candidate"
    RELATED = "related"


class ArgumentNodeType(enum.StrEnum):
    CLAIM = "claim"
    EVIDENCE = "evidence"
    COUNTER_CLAIM = "counter_claim"


class ArgumentEdgeType(enum.StrEnum):
    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    QUALIFIES = "qualifies"


class ModelProfile(enum.StrEnum):
    """LLM profiles the model manager routes between (spec section 8.2)."""

    TRIAGE = "triage"
    FAST = "fast"
    HEAVY = "heavy"
    EMBEDDING = "embedding"


class AnalysisRunType(enum.StrEnum):
    SCHEDULED = "scheduled"
    MANUAL = "manual"


class AnalysisRunStatus(enum.StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
