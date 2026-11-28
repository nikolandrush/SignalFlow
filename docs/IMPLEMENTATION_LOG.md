# Implementation Log

## 2026-11-28 — Phase 3 (Ingestion & Source Registry)

### Что сделано

- **Source Registry** (`ingestion/config_loader.py`, `ingestion/registry.py`):
  источники — конфигурация (YAML, `config/sources.yaml`), не код. Upsert
  идемпотентен по новому `Source.key`. `build_adapter()` выбирает механизм
  получения (`rss`/`telegram_html`) из `Source.config["adapter"]` —
  независимо от `source_group` (§2.1): один и тот же механизм может
  обслуживать официальный источник, агрегатор или агентурную сеть.
- **Адаптеры** (`ingestion/adapters/`): `RSSAdapter` и `TelegramHTMLAdapter`,
  оба адаптированы из прочитанных напрямую (не из Phase 0 инвентаризации —
  `src/parsers/*.py` SPEKTR не входил в тот обзор) модулей SPEKTR
  `src/parsers/rss_parser.py` и `telegram_parser.py` (§18: "не копируй код
  без проверки"). Telegram-адаптер реализует только публичный HTML-mirror
  (`t.me/s/<channel>`) — путь через Telethon-сессию (API id/hash,
  авторизованная сессия) НЕ перенесён: credentials для него не существуют в
  этом окружении, а §18 запрещает предполагать их наличие. Явно
  задокументированное ограничение: mirror отдаёт только ~20 последних
  постов без пагинации — не годится для исторического backfill.
- **Domain gate** (`ingestion/domain_gate.py`, формализует ADR-0009):
  статический путь — копирует `SourceDomain` источника как есть; динамический
  — keyword-overlap правило (`score_domain_match`, чистая функция, покрыта
  unit-тестами) по `Domain.config["gate_keywords"]`/`gate_min_match_ratio`.
- **Pipeline stage 1** (`ingestion/service.py`, `ingest_source()`):
  фетч → идемпотентный upsert по `uq_article_source_url` → domain gate →
  запись `SourceObservation` (ingestion latency), если `published_at`
  известен.
- **Amendment к схеме** (детали — `docs/DATA_MODEL.md`, "Amendments Phase 3"):
  реализация domain gate вскрыла, что единственная пара столбцов
  `Article.domain_determination_method`/`domain_gate_passed` не может
  выразить multi-domain требование §3 — заменена M2M-таблицей
  `article_domains`. Также добавлен `Source.key` (согласованность с
  `Domain.key`/`Topic.key`) и наконец применён ранее не применявшийся FK
  `canonical_sources.primary_article_id` (объявлен в Phase 2, молча
  пропущен автогенерацией). Миграция:
  `2a45dfe17cda_phase_3_per_domain_gate_result_source_.py`.
- Новая зависимость `beautifulsoup4` (очистка HTML в RSS/Telegram-контенте,
  переиспользованный паттерн SPEKTR) и `pyyaml` (уже была транзитивной,
  зафиксирована как прямая зависимость для Source Registry config).

### Тесты

- `tests/unit/test_rss_adapter.py` (6), `test_telegram_adapter.py` (7),
  `test_domain_gate.py` (5) — чистые/мокнутые через `httpx.MockTransport`,
  без сети.
- `tests/integration/test_ingestion_pipeline.py` (3) — реальный Postgres:
  статический gate, динамический gate (включая проверку "домен без
  keyword-пересечения не получает строку"), идемпотентность повторного
  запуска.
- `tests/integration/test_source_registry.py` (2) — парсинг
  `config/sources.yaml`, идемпотентность `sync_sources_to_db`.
- Добавлена fixture `db_session` в `tests/conftest.py` (прямой `AsyncSession`
  без прохождения через HTTP-слой, с truncate затронутых таблиц после теста).

### Проверки, пройденные на этом шаге

- `uv run pytest` — 29/29 (было 5 до Phase 3).
- `uv run ruff check src tests alembic` — чисто (после автофикса
  `timezone.utc` → `UTC` в новых тестах).
- `uv run mypy src` — чисто, 40 файлов.
- `uv run alembic upgrade head` — применилось чисто, схема проверена `\d`.

### Репозиторий

- Ветка `phase-3-ingestion` от `dev`. PR создаётся и мержится мной
  (gh CLI авторизован как `nikolandrush`, по указанию пользователя) —
  в `main` при этом ничего не мержится до отдельного запроса пользователя.

### Что осталось

- Normalization/canonical URL/hashing (pipeline stage 2–3, Phase 4) — ещё
  не реализованы; `Article.content_hash`/`simhash` остаются пустыми после
  ingestion.
- Никакого CLI/scheduler-вызова `ingest_source`/`sync_sources_to_db` —
  Phase 3 даёт только библиотечный слой, вызываемый явно (из тестов); сам
  APScheduler-процесс `worker` (ADR-0001/ADR-0007) — Phase 6.
- Telethon-путь Telegram-адаптера не перенесён (см. выше) — пересмотреть,
  если понадобится исторический backfill или более высокий лимит постов.

---

## 2026-11-28 — Phase 1 (Target Architecture)

Выполнено по прямому указанию пользователя после того, как он указал на
несогласованность предыдущего шага: Phase 2 была сделана без Phase 1, схема
БД взята прямо из §10 ТЗ без архитектурного разбора. Эта запись закрывает
тот разрыв.

### Что сделано

- `docs/ARCHITECTURE.md` — системный контекст, деплой (3 процесса:
  `api`/`worker`/`analysis-worker` из одного образа), границы модулей,
  cross-cutting (observability, security), открытые риски.
- `docs/PIPELINE.md` — все 11 этапов §4 с контрактами вход/выход и правилом
  идемпотентности на каждом, явно зафиксирован порядок: domain gate (этап 1)
  отдельно от cascade relevance (этап 5), cascade relevance строго до
  clustering (этап 7) — требование §1.2 п.2/п.4. Детализированы 7 подзадач
  scheduled analysis (§7.2) с явным отказом от "Dense network" как входа
  (подтверждённо не существует, Phase 0).
- `docs/DATA_MODEL.md` — ERD (mermaid), разбор каждой таблицы против §10 и
  находок Phase 0, два сознательных отличия от буквальной номенклатуры §10
  (объединение ClusterRelation/TemporalLink в одну таблицу с enum-типом;
  "Article" вместо "Article/Publication"), дизайн коллекций Qdrant
  (point id = article id, без отдельных векторов кластеров — агрегация на
  запрос), явные зафиксированные ограничения (нет DB-level инварианта
  domain_id/topic_id согласованности, нет unique на ClusterRelation).
- `docs/DECISIONS.md` — 10 ADR: монолит+3 процесса (ADR-0001),
  Postgres+Qdrant без pgvector (ADR-0002), Ollama через provider-интерфейс
  (ADR-0003), профили моделей без дефолтного тега (ADR-0004), единый способ
  эмбеддингов через Ollama (ADR-0005), GPU model manager с per-GPU учётом
  (ADR-0006), scheduler без message broker (ADR-0007), observability-стек
  (ADR-0008), domain gate отдельно от cascade (ADR-0009, формализация
  задним числом существующего разделения в схеме), cascade engine как
  многосигнальный комбинатор, не "keywords→LLM" (ADR-0010). Каждая — с
  1–2 рассмотренными и отклонёнными альтернативами, как требует §17.
- **Amendment к схеме Phase 2** (единственная найденная структурная
  проблема): `RelevanceDecision` допускала `domain_id IS NULL AND topic_id
  IS NULL` — решение без контекста, что противоречит §5.2. Добавлен
  `CHECK (domain_id IS NOT NULL OR topic_id IS NOT NULL)` в модель
  (`src/signalflow/db/models/relevance.py`) и миграция
  `3c36e86bab16_add_relevance_decision_context_check.py` (написана вручную —
  Alembic autogenerate не детектирует изменения CheckConstraint). Применена
  к локальной БД, проверена `\d relevance_decisions`.
- README.md обновлён: статус включает Phase 1, ссылки на новые документы,
  "Notes on scope" переписан — схема не "provisional pending Phase 1",
  а "reviewed in Phase 1".
- Остальная схема Phase 2 — проверена против ТЗ и находок Phase 0 и оставлена
  без изменений: уже соответствует многодоменности, multi-label/multi-cluster,
  раздельным метрикам надёжности, истории решений.

### Проверки, пройденные на этом шаге

- `uv run alembic upgrade head` — миграция применилась чисто.
- `psql \d relevance_decisions` — CHECK constraint присутствует.
- `uv run pytest` — 5/5 зелёные (без изменений по сравнению с Phase 2 — схема
  не менялась структурно, только добавлен constraint).
- `uv run ruff check src tests alembic` — чисто.
- `uv run mypy src` — чисто, 33 файла.

### Репозиторий

- Подключён GitHub-репозиторий `git@github.com:nikolandrush/SignalFlow.git`
  как `origin` (ранее созданный пользователем, содержал только placeholder
  README). Существующий Phase 0+2 код слит с этим README без потери истории
  исходного коммита.
- Созданы и запушены ветки `main` (стабильная) и `dev` (интеграционная).
  Рабочий процесс изменён по указанию пользователя: каждая фаза — в
  отдельной ветке от `dev`, слияние — через Pull Request, а не прямые
  коммиты в `dev`. Эта запись сделана в ветке `phase-1-architecture`.

### Что осталось

- Phases 3–8 — не реализованы (как и раньше).
- Два DB-уровневых инварианта сознательно не добавлены как constraint'ы
  (см. `docs/DATA_MODEL.md`, "Известные ограничения") — пересмотреть, если
  на практике возникнет дрейф данных.
- Dashboard-технология (Phase 7) и точные per-GPU VRAM лимиты (Phase 6) —
  отложенные решения, см. `docs/ARCHITECTURE.md` §10.

---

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
