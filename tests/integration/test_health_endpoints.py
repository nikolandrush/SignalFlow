from __future__ import annotations

import pytest

pytestmark = pytest.mark.integration


async def test_health_is_ok(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_ready_reports_dependency_checks(client):
    response = await client.get("/ready")
    assert response.status_code == 200
    body = response.json()
    assert set(body["checks"]) == {"postgres", "qdrant", "ollama"}
    # Postgres/Qdrant are expected to be up via docker-compose for this test;
    # Ollama is intentionally not part of this stack (spec §8.1) so it may
    # legitimately be False in a dev environment without it running.
    assert body["checks"]["postgres"] is True
    assert body["checks"]["qdrant"] is True
