# Implementation Log

## 2026-11-28 — Phase 0 (Discovery & Inventory) + Phase 2 (Project Foundation)

Выполнено по прямому указанию пользователя: Phase 1 (Target Architecture
docs — ARCHITECTURE.md/PIPELINE.md/DATA_MODEL.md/DECISIONS.md/ADR) **сознательно
пропущена** на этой итерации в пользу Phase 0 и Phase 2. Это отражено ниже как
явное решение, а не упущение.

### Что сделано

**Phase 0:**
- Подтверждено существование обоих source-репозиториев:
  - SPEKTR: `/home/nik/work/my/jobplace/news_forecast/docker_volumes/news_forecasting/`
  - Mooving Pugach: `/home/nik/work/my/militar/mooving_pugach/` (НЕ
    `open_promin/mooving_pugach/`).
- Два параллельных агента провели глубокую инвентаризацию каждого
  репозитория (структура, тесты, конфиги, миграции, docker, данные),
  результаты сведены в `docs/SOURCE_INVENTORY.md` с вердиктами
  reuse/adapt/rewrite/reject для каждого значимого модуля.
- Зафиксированы ключевые находки, влияющие на дальнейшую разработку:
  - SPEKTR's `topics/classifier.py` — явный антипаттерн "keyword count → LLM",
    запрещённый спецификацией §5; решающую логику каскада нужно писать с нуля.
  - `qwen3.6` НЕ подтверждён как надёжный production-тег (ломает JSON через
    `<think>`-режим) — зафиксировано в коде/докс самого SPEKTR.
  - "Dense network" в `forecasting/neural.py` — НЕ предобученная модель, а
    MLP, обучаемый заново на ~180 примерах при каждом вызове. Готовой модели
    для сценарной генерации не существует.
  - Готовых к прямому импорту PostgreSQL dump / Qdrant snapshot в обеих
    инспектируемых копиях репозиториев не найдено.
  - MapForge (геостек Pugach) — reject для SignalFlow v1, нет продуктового
    требования.

**Phase 2:**
- Создан отдельный git-репозиторий в `/home/nik/work/my/SignalFlow`
  (ветка `main`), независимый от исходных репозиториев.
- Технологический baseline по §13 ТЗ: Python 3.12, `uv` для зависимостей,
  FastAPI, SQLAlchemy 2.0 (async) + Alembic, PostgreSQL, Qdrant, Docker
  Compose.
- Структура пакетов под `src/signalflow/` отражает границы модулей из §13:
  `ingestion`, `processing`, `classification`, `clustering`,
  `argument_graph`, `llm_gateway`, `scheduler`, `vectorstore`, `api`,
  `core`, `db`, `observability`. Содержат только заглушки/интерфейсы —
  бизнес-логика Phases 3–8 не реализована.
- ORM-модель данных (`src/signalflow/db/models/`) — **провизорная**,
  собрана непосредственно из сущностей §10 ТЗ без полноценного Phase 1
  анализа. Ключевые инварианты спецификации заложены на уровне схемы:
  - `Source`/`SourceProfile`/`SourceObservation` — `source_reliability`,
    `information_latency_seconds`, `independent_corroboration_rate`
    разделены (не единый `trust_score`), §2.1.
  - `SourceDomain` — many-to-many источник↔домен с
    `determination_method` (manual/source_profile/rule/model), §3.
  - `ArticleTopic`, `ArticleClusterMembership` — many-to-many, не
    единичные `topic_id`/`cluster_id` колонки, §6.
  - `RelevanceDecision` — ровно три группы (`HIGH_CONFIDENCE_YES/NO`,
    `GRAY_ZONE`), привязка к (domain, topic) контексту,
    `superseded_by_id` для истории решений, отдельный
    `ProcessingStatus` на `Article` для технических ошибок (не
    путается с группами релевантности), §5.2.
  - `ClusterHistory`, `ClusterRelation` — история изменений кластеров и
    merge/split/continuation связи, §6.
  - `LLMCall.cache_key` — предусмотрен явный cache key материал
    (модель + версия промпта + вход), закрывает находку по
    `decision_cache.py` SPEKTR (§12).
  - `AnalysisRun` — версионирование запуска (`input_snapshot_ref`,
    `model_versions`, `prompt_versions`, `config_version`), §7.2.
- Alembic настроен на async + `Base.metadata` из моделей; автогенерация
  первой миграции дала 25 таблиц без ручных правок — миграция применена
  к локальному Postgres (docker-compose) и проверена `\dt`.
- `llm_gateway/provider.py` — provider-agnostic интерфейс (`Protocol`),
  бизнес-логика не завязана на Ollama SDK напрямую (§8.1).
  `ollama_provider.py` реализует только health-check и resolve_model на
  этом этапе — явно поднимает `ValueError`, если модель для профиля не
  сконфигурирована (не придумывает дефолтный тег, см. находку про
  qwen3.6).
- `vectorstore/qdrant_client.py` — `ensure_collection()` явно падает
  `EmbeddingModelMismatchError` при несовпадении размерности с уже
  существующей коллекцией, вместо тихого смешивания векторов (§8.3, §10).
  Паттерн взят по духу из Pugach's `qdrant_index.py` (переписан, не
  скопирован).
- `/health` (liveness) и `/ready` (readiness, пингует Postgres + Qdrant +
  Ollama) — закрывает находку о Pugach's DIS, который не пинговал внешние
  зависимости в своём `/ready` (§12, §14).
- Docker Compose поднимает только `postgres` + `qdrant` + `app`. **Ollama
  намеренно не включена в compose** — отдельный inference runtime по
  конфигурируемому URL (§8.1), как и в самом Pugach (его compose тоже не
  включает Ollama — подтверждённый паттерн).
- `.env.example` — все LLM model id (`SIGNALFLOW_MODEL_*`) оставлены
  пустыми намеренно: нет подтверждённого надёжного тега для прямого
  использования (см. находку по qwen3.6), заполняются вручную после
  проверки на целевой машине.

### Проверки, пройденные на этом шаге

- `docker compose up -d postgres qdrant` — оба контейнера healthy.
- `alembic revision --autogenerate` → `alembic upgrade head` — применилось
  чисто, 25 таблиц созданы, подтверждено `\dt` в psql.
- Приложение запускается (`uvicorn signalflow.main:app`), `GET /health` →
  `{"status":"ok"}`, `GET /ready` →
  `{"status":"degraded","checks":{"postgres":true,"qdrant":true,"ollama":false}}`
  (Ollama не поднята локально — ожидаемо, не баг).
- `uv run pytest` — 5/5 тестов зелёные (3 unit на конфиг, 2 integration на
  health/ready против реального Postgres/Qdrant).
- `uv run ruff check` — чисто (после `line-length=110`, `ignore=["B008"]`
  для `Depends(...)` default-паттерна FastAPI, и per-file-ignore `E501` для
  автогенерированных файлов Alembic).
- `uv run mypy src` — чисто, 33 файла.
- `qdrant-client` версия явно запинена `<1.13` под образ `qdrant:v1.12.4` в
  compose, чтобы убрать предупреждение о несовместимости major/minor версий.

### Что осталось

- Phase 1 (ARCHITECTURE.md / PIPELINE.md / DATA_MODEL.md / ADR) — не
  выполнена на этой итерации по прямому указанию пользователя. Текущая
  схема БД и границы модулей — рабочая отправная точка, но не прошли
  формальный архитектурный review с альтернативами/мотивацией.
- Phases 3–8: ingestion-адаптеры, cascade decision engine, Triage LLM,
  clustering/temporal linking, argument graph, LLM gateway business logic
  (chat/embed, model manager, GPU-aware queue), scheduler, dashboard,
  OpenTelemetry/Jaeger/Prometheus/Grafana — не реализованы, только
  заглушки пакетов с докстрингами-указателями на будущую фазу.
- Импорт исторических данных (Phase 8) не начат — обе инспекции Phase 0
  не нашли готовых к прямому импорту дампов/снапшотов в проверенных
  копиях репозиториев; доступ к живым БД SPEKTR/Pugach не проверялся.
