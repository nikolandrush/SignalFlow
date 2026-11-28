"""Liveness and readiness probes.

Pugach's DIS service only checked its own internal state in /health and
/ready, never pinging Ollama/Qdrant directly (see docs/SOURCE_INVENTORY.md,
"Подтверждённые ограничения"). SignalFlow's readiness probe explicitly pings
PostgreSQL, Qdrant and Ollama so a dependency outage surfaces here instead of
failing silently deeper in the pipeline (spec §12, §14).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from qdrant_client import AsyncQdrantClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from signalflow.api.deps import get_db_session, get_llm_provider, get_qdrant_client
from signalflow.llm_gateway.ollama_provider import OllamaProvider
from signalflow.vectorstore.qdrant_client import health_check as qdrant_health_check

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@router.get("/ready")
async def ready(
    db: AsyncSession = Depends(get_db_session),
    qdrant: AsyncQdrantClient = Depends(get_qdrant_client),
    llm: OllamaProvider = Depends(get_llm_provider),
) -> dict:
    checks = {}

    try:
        await db.execute(text("SELECT 1"))
        checks["postgres"] = True
    except Exception:
        checks["postgres"] = False

    checks["qdrant"] = await qdrant_health_check(qdrant)
    checks["ollama"] = await llm.health_check()

    overall_ok = all(checks.values())
    return {"status": "ok" if overall_ok else "degraded", "checks": checks}
