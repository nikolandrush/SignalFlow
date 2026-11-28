"""FastAPI dependency wiring. App-wide singletons are attached to
app.state in the lifespan context (main.py) and retrieved here via Request."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Request
from qdrant_client import AsyncQdrantClient
from sqlalchemy.ext.asyncio import AsyncSession

from signalflow.core.config import Settings
from signalflow.llm_gateway.ollama_provider import OllamaProvider


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.db.session_factory() as session:
        yield session


def get_qdrant_client(request: Request) -> AsyncQdrantClient:
    return request.app.state.qdrant


def get_llm_provider(request: Request) -> OllamaProvider:
    return request.app.state.llm_provider
