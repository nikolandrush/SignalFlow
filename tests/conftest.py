from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from signalflow.core.config import get_settings
from signalflow.db.base import build_engine, build_session_factory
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


# Tables touched by integration tests that write directly to the database
# (not through the app), truncated after each test so tests stay independent
# without needing per-test transaction/savepoint plumbing.
_TRUNCATE_AFTER_TEST = (
    "source_observations",
    "article_domains",
    "article_topics",
    "article_entities",
    "articles",
    "source_domains",
    "sources",
    "domains",
)


@pytest.fixture
async def db_session():
    """A real AsyncSession against the local docker-compose Postgres —
    integration-level, same as `client` but without going through the app."""
    settings = get_settings()
    engine = build_engine(settings)
    session_factory = build_session_factory(engine)
    async with session_factory() as session:
        yield session
        await session.rollback()
        await session.execute(text(f"TRUNCATE TABLE {', '.join(_TRUNCATE_AFTER_TEST)} CASCADE"))
        await session.commit()
    await engine.dispose()
