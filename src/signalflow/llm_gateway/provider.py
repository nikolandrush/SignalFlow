"""Provider-agnostic LLM interface.

Business logic (cascade engine, clustering, scheduled analysis) depends only
on this interface, never on the Ollama SDK directly (spec §8.1). Full
chat/embed call paths, retry/backoff, circuit breaker and the GPU-aware model
manager are built out in Phase 6; this module defines the seam they plug
into.
"""

from __future__ import annotations

from typing import Protocol

from signalflow.db.models.enums import ModelProfile


class LLMProvider(Protocol):
    async def health_check(self) -> bool: ...

    async def resolve_model(self, profile: ModelProfile) -> str:
        """Return the configured model id for a profile (triage/fast/heavy/embedding)."""
        ...
