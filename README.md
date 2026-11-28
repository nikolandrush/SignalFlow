# SignalFlow

Configurable Intelligence Platform for collecting, correlating and analyzing
multi-source signals: official sources, news aggregators/Telegram channels,
and an agent network of early/unverified signals. Cascades cheap relevance
checks before any LLM call, clusters events across days, builds an
argument/evidence graph, and runs scheduled deep analysis (cluster
verification, storylines, scenarios, forecasts) through a local Ollama
runtime.

Full specification: [`docs/SIGNALFLOW_CLAUDE_CODE_SPEC.md`](docs/SIGNALFLOW_CLAUDE_CODE_SPEC.md).
Source inventory from the SPEKTR/Pugach predecessor projects:
[`docs/SOURCE_INVENTORY.md`](docs/SOURCE_INVENTORY.md).
Architecture, pipeline, data model and ADRs:
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md),
[`docs/PIPELINE.md`](docs/PIPELINE.md),
[`docs/DATA_MODEL.md`](docs/DATA_MODEL.md),
[`docs/DECISIONS.md`](docs/DECISIONS.md).
Running log of decisions and progress:
[`docs/IMPLEMENTATION_LOG.md`](docs/IMPLEMENTATION_LOG.md).

## Status

Phase 0 (discovery/inventory), Phase 1 (target architecture), Phase 2
(project foundation) and Phase 3 (ingestion & Source Registry) are in
place: a config-driven Source Registry, RSS and Telegram-HTML-mirror
adapters, and the early domain gate (static + dynamic) actually ingest and
gate articles end-to-end against a real Postgres. The cascade engine,
clustering, LLM gateway business logic and scheduled analysis (Phases
4–8) are not yet implemented.

## Requirements

- Python 3.12+
- [`uv`](https://docs.astral.sh/uv/) for dependency management
- Docker + Docker Compose (PostgreSQL, Qdrant)
- A separately running [Ollama](https://ollama.com) instance (NOT started by
  this project's docker-compose — see spec §8.1: inference runtime is
  external, reachable via `SIGNALFLOW_OLLAMA_BASE_URL`)

## Local setup

```bash
cp .env.example .env
# edit .env: set DB password, Qdrant URL, Ollama URL, and verified model tags
# (do not assume a default model tag — see spec §8.2 and docs/SOURCE_INVENTORY.md)

uv sync --extra dev

docker compose up -d postgres qdrant

uv run alembic upgrade head

uv run uvicorn signalflow.main:app --reload --port 8000
```

Check the service:

```bash
curl http://localhost:8000/health   # liveness
curl http://localhost:8000/ready    # readiness — pings Postgres, Qdrant, Ollama
```

## Source Registry

`config/sources.yaml` declares sources as data (spec §13) — see the file
for the format; its three entries are placeholders, not real production
sources. Loading it requires the referenced `Domain` rows to already
exist. Example:

```python
from signalflow.ingestion.config_loader import load_sources_config, sync_sources_to_db

entries = load_sources_config(Path("config/sources.yaml"))
await sync_sources_to_db(session, entries)  # idempotent — safe to re-run
```

There is no CLI/scheduled wiring for this yet (Phase 3 only implements
Source Registry + adapters + domain gate as a library; scheduling is
Phase 6/ADR-0007).

## Running tests

```bash
uv run pytest
```

## Common commands

See the [`Makefile`](Makefile): `make install`, `make test`, `make lint`,
`make up`, `make down`, `make migrate`, `make revision msg="..."`.

## Project layout

```
src/signalflow/
  core/            settings (pydantic-settings, env-driven — spec §18 "не зашивай в код")
  db/               SQLAlchemy models + async session (PostgreSQL = source of truth, spec §10)
  vectorstore/      Qdrant adapter, embedding-model/dimension mismatch guard
  llm_gateway/      provider-agnostic LLM interface + Ollama adapter (spec §8.1)
  ingestion/        Source Registry, RSS/Telegram adapters, early domain gate (Phase 3, done)
  processing/       normalization, canonical URL, hashing/SimHash, NER, embeddings (Phase 4)
  classification/   cascade relevance decision engine + Triage LLM (Phase 4)
  clustering/       multi-label topics, event clustering, temporal links (Phase 5)
  argument_graph/   argument & evidence mapping (Phase 5)
  scheduler/        scheduled deep analysis (Phase 6)
  api/              FastAPI app, health/readiness routes
alembic/            database migrations
tests/              unit + integration tests
docs/                SOURCE_INVENTORY.md, IMPLEMENTATION_LOG.md
```

## Notes on scope

The PostgreSQL schema (section 10 entities: Source, Article, EventCluster,
RelevanceDecision, AnalysisRun, etc.) built during Phase 2 has since been
reviewed against the architecture in Phase 1 — see
[`docs/DATA_MODEL.md`](docs/DATA_MODEL.md) for the entity-by-entity
rationale and the one amendment it produced (a CHECK constraint on
`relevance_decisions`). Service decomposition, storage, LLM/model-routing,
GPU management, scheduler and observability decisions are recorded as ADRs
in [`docs/DECISIONS.md`](docs/DECISIONS.md).
