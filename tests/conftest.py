from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from signalflow.main import create_app


@pytest.fixture
async def client():
    """An httpx client wired to the real app, with its lifespan (DB/Qdrant
    engine setup) actually run — integration-level, requires the local
    docker-compose services (postgres, qdrant) to be up."""
    from asgi_lifespan import LifespanManager

    app = create_app()
    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as c:
            yield c
