# Source Inventory — SPEKTR & Mooving Pugach

Инвентаризация выполнена статическим анализом исходников (без запуска кода,
без изменения source-репозиториев). Для каждого модуля-кандидата: reuse /
adapt / rewrite / reject + причина. Секреты не читались и не выводились.

Пути источников:
- SPEKTR: `/home/nik/work/my/jobplace/news_forecast/docker_volumes/news_forecasting/`
- Mooving Pugach: `/home/nik/work/my/militar/mooving_pugach/`
  (не путать с `/home/nik/work/my/open_promin/mooving_pugach/` — другой проект)

---

## 1. Mooving Pugach

### Структура репозитория

Два реально реализованных backend-сервиса, два задокументированных стаба,
geospatial-фронтенд, объёмный research-слой исторических данных:

- **`services/doctrine/`** (DIS, Doctrine Intelligence Service) — FastAPI-сервис
  доктринального retrieval. Точка входа `api/main.py` (`/health`, `/ready`,
  `/v1/...`). Слои: `core/model` + `core/ports` (домен/интерфейсы),
  `adapters/{ingestion,extraction,llm,retrieval,review,storage,synthesis}`
  (инфраструктура), `domain_engines/doctrine/` (бизнес-логика), `pipelines/`
  (16 batch-скриптов). **610 тестов** подтверждено `pytest --collect-only`
  (README сервиса называет устаревшую цифру 244 — отставшая документация).
- **`mapforge/`** — геопространственный компилятор карт миссии.
  **433 теста** подтверждено `pytest --collect-only`.
- **`services/historical-strategy/`** (HSIS) — только `HSIS.md`, **нет кода**,
  подтверждён как чистый placeholder.
- **`services/operational/`** (OIS) — только `OIS.md`, нет кода, **но** есть
  данные: `data/deepstatemap/daily/` — 763 GeoJSON, 916 MB, архив линии
  фронта DeepStateMap с 2022-04-03.
- **`frontend/`** — React 19 + TypeScript + Vite.
- **`research/historical-data/`** — 4.8 GB EDA по VIINA/UCDP/UAControlMap.
- **`docker-compose.yml`**: `doctrine`, `qdrant`, `frontend`, `cloudflared`.
  **MapForge и Ollama не в compose** — подтверждает паттерн, который SignalFlow
  требует: inference runtime отдельно от бизнес-контейнеров (спец. §8.1).
- Кросс-импорт `mapforge/src` ↔ `services/doctrine` **отсутствует** (grep не
  нашёл ни одного `import`) — строгая HTTP-граница между сервисами подтверждена
  фактически.

### Модули-кандидаты

| Модуль | Путь | Вердикт | Причина |
|---|---|---|---|
| Embedder (OpenAI-compatible endpoint) | `services/doctrine/adapters/retrieval/embedder.py` | **reuse** | Чистый адаптер на `urllib`, retry (3 попытки, backoff 2/8с) только на retryable-статусы (429/500/502/503/504), batching, fail-fast при частичном ответе. Соответствует §8.3 ТЗ. |
| Qdrant adapter | `services/doctrine/adapters/retrieval/qdrant_index.py` | **reuse** | Единая сигнатура с file-based индексом. Хранит embedding-модель в зарезервированной точке коллекции (id=0) → mismatch виден явно. Source-restricted retrieval через Qdrant filter. Пересборка коллекции при смене размерности. Покрывает §8.3 и §10. |
| EmbeddingIndex (JSONL/in-memory fallback) | `services/doctrine/adapters/retrieval/embedding_index.py` | **reuse** | Явно задокументированный ограниченный режим, читаемый JSONL, graceful empty-index. Соответствует §10 ("простой file/in-memory fallback по образцу Pugach"). |
| LLM chat adapter (retry/backoff) | `services/doctrine/adapters/llm/openai_chat.py` | **adapt** | Паттерн retry хороший, но backoff **без jitter** (фиксированные 2/8с) — риск thundering herd при нескольких параллельных воркерах SignalFlow. Добавить jitter. |
| statement_parsing.py (LLM-output → structured data, quote-grounding) | `services/doctrine/adapters/extraction/statement_parsing.py` | **adapt** | "malformed output costs one item, not the run"; verbatim-quote verification — прямой аналог grounding из §7.1/§13. Специфично для доктринальных statements — обобщить под relevance decision / triage verdict. |
| review_parsing.py | `services/doctrine/adapters/review/review_parsing.py` | **adapt** | Паттерн узкого вопроса reviewer-модели (не повторная проверка того, что уже гарантировано кодом) прямо переносим на Triage LLM (§5.3). |
| doctrine_json_store.py | `services/doctrine/adapters/storage/doctrine_json_store.py` | **adapt** | Generic JSON repository — полезен как референс для file-fallback режима; PostgreSQL — source of truth для SignalFlow (§10), прямое использование ограничено dev/test. |
| `/health` + `/ready` эндпоинты | `services/doctrine/api/main.py:185-212` | **adapt** | Хорошее разделение liveness/readiness, но **не пингует** Ollama/Qdrant напрямую — только собственное состояние данных. Расширить явным health-check внешних зависимостей (§12). |
| domain_engines/doctrine/* (pattern_clustering, semantic_grouping, contradiction, consensus) | `services/doctrine/domain_engines/doctrine/` | **rewrite** | Концептуально близко к cluster verification / argument analysis SignalFlow, но жёстко завязано на доктринальную модель (Statement/Rule/Pattern). Переписать под `EventCluster`/`ArgumentNode`/`ArgumentEdge`. |
| pipelines/* (16 batch-скриптов) | `services/doctrine/pipelines/` | **rewrite** | Архитектурный паттерн (fetch→ingest→extract→review→synthesize→export отдельными скриптами) повторить; содержание доктринально-специфично. |
| MapForge geospatial stack целиком | `mapforge/` | **reject** (для SignalFlow) | §13 ТЗ прямо предупреждает не тащить геостек без конкретного требования. SignalFlow анализирует текстовые потоки, не компилирует тактические карты. Точечно геокодирование — только если появится продуктовое требование. |
| HSIS | `services/historical-strategy/HSIS.md` | **reject (нет кода)** | Подтверждённый placeholder. |
| OIS (код сервиса) | `services/operational/OIS.md` | **reject (нет кода)** | Сервис не начат; данные `deepstatemap/` — отдельно, см. ниже. |
| deepstatemap daily snapshots | `services/operational/data/deepstatemap/` | **reuse (как данные)** | 763 GeoJSON, 916 MB, с 2022-04-03 — потенциальный исторический контекст для domain=military (аналог роли GDELT/MediaCloud, §2.2). Fetch-скрипты можно адаптировать как источник исторических данных. |
| Frontend (React/MapLibre) | `frontend/`, `mapforge/web/` | **reject (как есть)** | UI специфичен для карты фронта/доктрины — другая предметная область, чем dashboard SignalFlow (§13). Технологический стек (React 19+Vite+TS) можно взять как референс. |

### Подтверждённые ограничения (раздел 12 ТЗ)

- **Отсутствие health check Ollama** — подтверждено: `/health`/`/ready` проверяют только собственные данные.
- **Отсутствие circuit breaker** — подтверждено, grep не нашёл реализации.
- **Отсутствие rate limiting исходящей нагрузки** — подтверждено; есть только реакция на входящий 429.
- **Retry/backoff без jitter** — подтверждено фактическим кодом (`BACKOFF_SECONDS = [2, 8]`).
- **Риск truncation/num_ctx** — переменная `DOCTRINE_LLM_NUM_CTX` существует (`config/settings.py:159`), но лог/проверка факта truncation не найдена — требует проверки.
- **Malformed JSON от LLM** — обрабатывается хорошо (НЕ подтверждённое ограничение, образец для переноса).

### Данные для импорта

| Данные | Путь | Формат/объём | Происхождение | Чувствительность |
|---|---|---|---|---|
| VIINA/UCDP/UAControlMap | `research/historical-data/` | 4.8 GB, raw+derived+EDA | Публичные открытые репозитории (`raw/MANIFEST.csv` с URL/sha256/датой) | Публичные данные о конфликте; методологическая оценка качества каждого источника в `ИТОГОВЫЙ_ОТЧЁТ.md` — полезный прецедент для §2.1. |
| DeepStateMap daily | `services/operational/data/deepstatemap/daily/` | 763 GeoJSON, 916 MB, с 2022-04-03 | Собственный архив + сторонний daily-архив как cross-check | Сторонний публичный сервис — проверить лицензию перед использованием как канонический источник. |
| Доктринальный корпус DIS | `services/doctrine/data/doctrine/{corpus,chunks,index,schema}` | 109 MB | RUSI-отчёты и аналогичные открытые источники | Не относится к domain SignalFlow напрямую; паттерн ingestion→chunking→embedding→index переносим. |
| `.env.example` | корень, `services/doctrine/` | 3 переменные в root example | — | Секреты не читались/не выводились. |

### Неопределённости/требует проверки

- Реальный прогон тестов (не только collection) не выполнялся — нужен live Qdrant/Ollama.
- Защита от truncation в `openai_chat.py` требует построчной проверки.
- Переключатель Qdrant↔file-fallback в проде не до конца протрассирован.
- Лицензия/условия использования DeepStateMap и VIINA/UCDP архивов не найдены явно — проверить перед включением в SignalFlow как канонические данные.

---

## 2. SPEKTR

### Структура репозитория

Python 3.12, `pyproject.toml` (uv/hatchling), 24 пакета под `src/`, 14 test-файлов
(1208 строк, реальные unit-тесты — импортируют конкретные функции и проверяют
конкретные значения). Alembic-миграции в `alembic/`. Docker Compose: `postgres`
(pgvector/pgvector:pg16), `qdrant`, `pgadmin`, `app` (FastAPI dashboard +
scheduler), `cloudflared`. Конфигурация — `config/settings.py` (pydantic-settings)
+ YAML (`sources.yaml`, `topic_keywords.yaml`, `forecasting.yaml`,
`entity_aliases.yaml`, `strategic_tracks.yaml`, `event_types.yaml`, `runtime.yaml`).
CLI-скрипты в `scripts/` (35 файлов). Frontend — встроенный dashboard
(`src/dashboard/`, Jinja/статика). Данные в `./data/postgres`/`./data/qdrant`
на момент инспекции практически пусты; `backups/` отсутствует.

### Модули-кандидаты

| Модуль | Путь | Вердикт | Причина |
|---|---|---|---|
| SimHash + near-dup | `src/dedup/similarity.py` | **reuse** | Корректный 64-бит SimHash на шинглах, hamming distance, покрыт тестами. Чистая функция без зависимостей на БД. |
| Content hashing/дедуп repository | `src/dedup/repository.py`, `run_dedup.py` | **adapt** | Логика привязана к конкретной Postgres-схеме SPEKTR; переносить алгоритм, не ORM-слой. |
| Canonical URL | `src/normalization/url_normalizer.py` | **reject/rewrite** | Это НЕ canonical URL resolution — просто `scheme://netloc/path` без очистки tracking-параметров, без разрешения редиректов, без определения первоисточника среди перепечаток. Не закрывает §5.1 ТЗ. Написать заново. |
| Embeddings (SentenceTransformers, Qwen3-Embedding-0.6B) | `src/models/embeddings.py` | **adapt** | Корректный выбор модели (1024-dim, matching §8.3), но `MODEL_PATH` зашит абсолютным путём на другую машину (`embeddings.py:13-17`) — непереносимо, нужен настраиваемый HF-путь. GPU-назначение конфликтует с мёртвыми переменными `.env.example` (`GPU_TOPIC_LLM/GPU_EMBEDDINGS/GPU_NER` никем не читаются — config drift). |
| NER (spaCy multilingual) | `src/entities/extractor.py` | **adapt** | spaCy `xx_ent_wiki_sm`, нормализация алиасов. Работает, покрыт тестом, но `confidence=0.8` — константа, не реальная уверенность модели (`extractor.py:64`); нужен честный confidence или явная маркировка "rule-constant". |
| Entity aliasing | `src/entities/aliases.py` | **reuse** | Независимая чистая функция нормализации имён сущностей. |
| Topic classification / "каскад" | `src/topics/classifier.py` | **reject (как каскад), adapt (как один из сигналов)** | Это ровно антипаттерн, запрещённый §5 ТЗ: "keyword count → LLM" с порогами `min_keywords_for_relevant`/`min_keywords_for_probably_relevant` (`classifier.py:97-109`), один сигнал напрямую определяет YES/NO. Keyword YAML и LLM-промпт можно использовать как ОДИН из входных сигналов нового многосигнального cascade engine, решающую логику писать заново. |
| Clustering similarity formula | `src/clustering/similarity.py` | **adapt** | Формула `0.5*embedding + 0.3*entity + 0.2*topic` подтверждена буквально (`similarity.py:33-47`), матчит §6 ТЗ. Веса захардкожены — вынести в конфиг. |
| Daily clustering / cluster assignment | `src/clustering/build_daily_clusters.py`, `cluster_weighter.py`, `repository.py` | **adapt** | Работающая логика, но нужно проверить/адаптировать под many-to-many article↔cluster из §6 (multi-membership не проверен). |
| Cross-day linking / temporal trends | `src/temporal/*.py` | **adapt** | Хорошо декомпозированный модуль с конфигурируемыми весами (`link_weight_embedding/entity/topic/track/transition`, `settings.py:170-174`) — образец правильной конфигурируемости. Покрыт тестами. |
| Argument map | `src/argument_map/*.py` | **adapt** | Присутствует и тестируется, требует адаптации под ArgumentNode/Edge/Evidence из §10 ТЗ. |
| Ollama client (chat_json) | `src/llm/client.py` | **reuse (как основа adapter)** | `tenacity` retry/backoff, `json_repair` fallback, `keep_alive`, обработка qwen3 `<think>`-режима, логирование хэшей без утечки контента. Нет circuit breaker/rate limiting. Спрятать за provider-интерфейс (§8.1), логику переиспользовать почти как есть. |
| Model manager (VRAM eviction) | `src/llm/model_manager.py` | **reuse** | `/api/ps` опрос, `unload_model` с verify-циклом (реально проверяет исчезновение модели, не просто отправляет unload), `ensure_only()` с двухпроходной эвикцией. Закрывает §9 почти полностью. Не хватает per-GPU VRAM учёта и queue/semaphore для конкурентных вызовов. |
| Persistent LLM decision cache | `src/llm/decision_cache.py` | **adapt** | Postgres upsert, graceful degradation. Ключ кэша = `hash(domain + raw_key)` БЕЗ модели/версии промпта в составе ключа (`decision_cache.py:58`) — риск "смена модели молча переиспользует старые решения", прямо то, от чего предостерегает §12. Исправить формирование ключа. |
| Scenario generation / heavy analysis | `src/forecasting/scenario.py`, `heavy_analysis.py`, `retro.py` | **adapt** | Документированная оркестрация жизненного цикла тяжёлой модели (ensure_only → сценарии → отчёты → unload) — хороший образец для планового запуска. |
| "Dense network" forecasting baseline | `src/forecasting/neural.py` | **reject как "готовая модель", adapt как референс-рецепт** | **НЕ предобученная модель.** Маленький MLP (32→16→1), обучается заново при каждом вызове на ~180 примерах (`neural.py:38,98-112`) — нет сохранённых весов/артефакта. §7.2 ТЗ прямо требует не выдумывать наличие готовой модели — подтверждаю: готовой Dense-модели нет. |
| Bayesian forecasting (Beta-prior) | `src/forecasting/bayesian.py`, `scorer.py`, `hypothesis.py`, `outcomes.py` | **adapt** | Конфигурируемые evidence blocks (`config/forecasting.yaml:33-73`) — образец конфигурируемости весов/порогов. |
| Forecast cards / explainer / keywords | `src/forecasting/cards.py`, `explainer.py`, `keywords.py`, `feature_extractor.py` | **adapt** | Используют `qwen2.5:14b` для explainer; явное документированное решение избегать qwen3.6 (ломает строгий JSON из-за reasoning-режима). |
| Scheduler (APScheduler, 2x/day) | `src/scheduler.py` | **reuse** | Подтверждает §7 буквально: расписание 02:00/13:30 UTC читается из `config/forecasting.yaml:11`, не зашито в код. `max_instances=1`, `coalesce=True`, `misfire_grace_time` — корректные anti-overlap guard'ы. |
| Source registry schemas | `src/sources/schemas.py`, `registry.py`, `config_loader.py` | **adapt** | `SourceLayerName = Literal["official","media","observer","agent","archive","other"]` частично покрывает 3 группы ТЗ, но это одно поле на источник (не многодоменность), и нет разделения `source_reliability`/`information_latency`/`independent_corroboration` — только единый `default_weight`. Модель данных переработать под §2.1. |
| Dashboard (FastAPI + Jinja) | `src/dashboard/api.py`, `app.py`, `auth.py`, `schemas.py` | **adapt** | Рабочий минимальный UI с cookie-auth, покрыт тестами. Референс для минимального dashboard SignalFlow, требует перепривязки к новой модели данных. ⚠️ `dashboard_password: str = "admin"` как default (`settings.py:81`) — такого default в SignalFlow быть не должно. |
| GDELT / MediaCloud / Telegram parsers | `src/parsers/*.py`, `src/mediacloud/*.py` | **adapt** | Зрелые парсеры с троттлингом и ротацией токен-пула (`settings.py:38-59`). В SPEKTR GDELT/MediaCloud используются "наравне" с остальными источниками — §2.2 ТЗ требует явного разделения на historical-context слой, при переносе архитектурно развести. |

### Подтверждённые ограничения (раздел 12 ТЗ)

- **Нет rate limiting / circuit breaker для Ollama** — подтверждено (`grep -rln "circuit\|RateLimit\|rate_limit" src/` — ноль совпадений).
- **Нет GPU monitoring через Prometheus/Grafana** — подтверждено, нет зависимостей и сервисов в compose.
- **Риск некорректного JSON от LLM** — частично закрыто: `json_repair` fallback и проверка типа контейнера, но нет JSON Schema validation и нет лимита на repair-попытки.
- **Риск VRAM-конфликтов** — закрыт на уровне "одна модель за раз" глобально, не per-GPU — не полностью закрывает многокарточный сценарий §9 (4 GPU).
- **Неопределённость runtime model ID** — подтверждена и документирована самими авторами (`docs/SESSION_pipeline_demo_2026-06-30.md:205-230`): зафиксированное решение `pipeline=qwen2.5:7b`, `heavy=qwen2.5:14b`; **`qwen3.6` отложена как экспериментальная** (ломает строгий JSON через `<think>`-режим) — **не считать `qwen3.6:latest` подтверждённым production-тегом**.
- **Разрозненные prompt templates, нет versioning** — подтверждено: промпты как f-строки прямо в модулях, без реестра версий.
- **Кеш LLM-решений без модели в ключе** — подтверждено (см. `decision_cache.py` выше).
- **Streaming/batching генеративных вызовов** — не подтверждено; одиночный синхронный `chat(...)` без `stream=True`.

### Данные для импорта

- **Конфиги источников**: `config/sources.yaml`, `config/topic_keywords.yaml` (+ расширенный исторический словарь), `config/entity_aliases.yaml`, `config/strategic_tracks.yaml`, `config/event_types.yaml` — пригодны к разбору и частичному переносу.
- **PostgreSQL/Qdrant данные**: в этой копии репозитория фактически **отсутствуют или недоступны** — `data/postgres` защищён правами (вероятно bind-mount активного контейнера), `data/qdrant` ~20KB. `backups/` с `pg_dump`/snapshot **не найдено**, хотя `scripts/backup_databases.sh` документирует процедуру. **Вывод: реальные исторические данные SPEKTR для импорта в этой копии недоступны** — нужен доступ к работающему контейнеру/БД либо отдельно лежащие бэкапы.
- **MediaCloud query drafts**: `docs/mediacloud_request/` — вспомогательные материалы, не данные.
- Чувствительность: реальный `.env` присутствует в репозитории — **не читался и не копировался** (DB_PASSWORD, TUNNEL_TOKEN, API-токены ACLED/MediaCloud, SESSION_SECRET, DASHBOARD_PASSWORD).

### Неопределённости/требует проверки

- Реальный объём исторических данных в живой БД (нужен доступ к поднятому docker-compose стеку SPEKTR).
- Фактическое качество кластеризации/мультиязычной обработки — требует прогона pipeline, не выводится из чтения кода.
- Глубина покрытия argument_map/scenario/retro по edge-cases (противоречия, недостаточность доказательств) не проверялась детально.
- Актуальность исторических docs относительно кода — дрейф документации vs код уже зафиксирован самими авторами.

---

## 3. Сводные выводы для Phase 1/2

- **Три группы источников (§2.1)**: ни SPEKTR (`SourceLayerName` — одно поле, единый `default_weight`), ни Pugach не реализуют модель из ТЗ целиком. SignalFlow должен спроектировать `Source`/`SourceProfile` с нуля, беря только форму (многодоменность, раздельные метрики) — см. `src/signalflow/db/models/sources.py`.
- **Каскадная фильтрация (§5)**: SPEKTR-классификатор — образец антипаттерна, который ТЗ прямо запрещает. Решающую логику cascade engine нужно писать заново; keyword/embedding/NER-сигналы из SPEKTR пригодны как источники признаков, не как финальное решение.
- **Ollama adapter/model manager**: `src/llm/client.py` и `src/llm/model_manager.py` из SPEKTR — лучший кандидат на reuse почти как есть (спрятать за provider-интерфейс). Pugach's `embedder.py`/`qdrant_index.py` — лучший кандидат для embeddings/Qdrant-слоя.
- **"Dense network"**: подтверждённо не существует как готовый артефакт — в SignalFlow сценарная генерация не должна зависеть от него как от обязательного входа.
- **MapForge**: не включать в SignalFlow v1 — нет продуктового требования, явное предупреждение ТЗ §13.
- **Исторические данные**: ни в SPEKTR, ни в Pugach не найдено готовых к прямому импорту PostgreSQL/Qdrant снапшотов в этой инспекции. DeepStateMap/VIINA/UCDP у Pugach — потенциальный historical-context слой (§2.2), но лицензия не проверена.
