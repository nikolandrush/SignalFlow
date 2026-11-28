"""Ollama adapter implementing LLMProvider.

Ollama runs as a separate runtime, outside this project's docker-compose
(spec §8.1) — reachable at a configurable URL. This module only provides
health-checking and model-profile resolution needed for Phase 2's readiness
probe; chat/embed call paths with retry/backoff/circuit-breaker and the
GPU-aware model manager belong to Phase 6.
"""

from __future__ import annotations

import httpx

from signalflow.core.config import Settings
from signalflow.db.models.enums import ModelProfile


class OllamaProvider:
    def __init__(self, settings: Settings) -> None:
        self._base_url = settings.ollama_base_url
        self._profiles = {
            ModelProfile.TRIAGE: settings.model_triage,
            ModelProfile.FAST: settings.model_fast,
            ModelProfile.HEAVY: settings.model_heavy,
            ModelProfile.EMBEDDING: settings.model_embedding,
        }

    async def health_check(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                response = await client.get(f"{self._base_url}/api/tags")
                return response.status_code == 200
        except httpx.HTTPError:
            return False

    async def resolve_model(self, profile: ModelProfile) -> str:
        model_id = self._profiles.get(profile, "")
        if not model_id:
            raise ValueError(
                f"No model id configured for profile '{profile.value}'. "
                "Set it explicitly via SIGNALFLOW_MODEL_* env vars — "
                "do not assume a default runtime tag (spec §8.2)."
            )
        return model_id
