"""FastAPI application factory. Wires up DB engine, Qdrant client and the
LLM provider for the app lifespan, and mounts the API routers."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from signalflow.api.routes import health
from signalflow.core.config import get_settings
from signalflow.db.base import Database
from signalflow.llm_gateway.ollama_provider import OllamaProvider
from signalflow.observability.logging import configure_logging
from signalflow.vectorstore.qdrant_client import build_qdrant_client


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings)

    app.state.settings = settings
    app.state.db = Database(settings)
    app.state.qdrant = build_qdrant_client(settings)
    app.state.llm_provider = OllamaProvider(settings)

    yield

    await app.state.db.dispose()
    await app.state.qdrant.close()


def create_app() -> FastAPI:
    app = FastAPI(title="SignalFlow", version="0.1.0", lifespan=lifespan)
    app.include_router(health.router)
    return app


app = create_app()
