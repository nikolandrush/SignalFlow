# SignalFlow — Data Model (Phase 1)

Схема в `src/signalflow/db/models/` была создана в Phase 2 как провизорная —
взятая напрямую из перечня сущностей §10 ТЗ без отдельного архитектурного
разбора. Этот документ — тот самый разбор задним числом: проверяет каждую
таблицу против требований ТЗ и находок `docs/SOURCE_INVENTORY.md`, фиксирует
осознанные отличия от буквального списка §10 и применяет один найденный
структурный дефект (раздел "Amendments" в конце).

## ERD

```mermaid
erDiagram
    DOMAIN ||--o{ TOPIC : "has"
    DOMAIN ||--o{ SOURCE_DOMAIN : "scopes"
    SOURCE ||--o{ SOURCE_DOMAIN : "tagged with"
    SOURCE ||--o{ SOURCE_PROFILE : "history of"
    SOURCE ||--o{ SOURCE_OBSERVATION : "emits"
    SOURCE ||--o{ ARTICLE : "publishes"

    ARTICLE }o--|| CANONICAL_SOURCE : "resolves to"
    ARTICLE }o--o| ARTICLE : "reposted_from"
    ARTICLE ||--o{ ARTICLE_DOMAIN : "gated per domain"
    DOMAIN ||--o{ ARTICLE_DOMAIN : "scopes"
    ARTICLE ||--o{ ARTICLE_TOPIC : "labeled"
    TOPIC ||--o{ ARTICLE_TOPIC : "labels"
    ARTICLE ||--o{ ARTICLE_ENTITY : "mentions"
    ENTITY ||--o{ ARTICLE_ENTITY : "mentioned in"

    ARTICLE ||--o{ RELEVANCE_DECISION : "decided"
    DOMAIN ||--o{ RELEVANCE_DECISION : "context"
    TOPIC ||--o{ RELEVANCE_DECISION : "context"
    RELEVANCE_DECISION }o--o| LLM_CALL : "triage via"
    RELEVANCE_DECISION }o--o| RELEVANCE_DECISION : "superseded_by"

    ARTICLE ||--o{ ARTICLE_CLUSTER_MEMBERSHIP : "belongs to"
    EVENT_CLUSTER ||--o{ ARTICLE_CLUSTER_MEMBERSHIP : "contains"
    DOMAIN ||--o{ EVENT_CLUSTER : "scopes"
    EVENT_CLUSTER ||--o{ CLUSTER_RELATION : "from/to"
    EVENT_CLUSTER ||--o{ CLUSTER_HISTORY : "logs"

    EVENT_CLUSTER ||--o{ ARGUMENT_NODE : "has"
    ARGUMENT_NODE ||--o{ ARGUMENT_EDGE : "from/to"
    ARGUMENT_NODE ||--o{ EVIDENCE : "grounded by"
    ARTICLE ||--o{ EVIDENCE : "grounds"

    ANALYSIS_RUN ||--o{ LLM_CALL : "contains"
    ANALYSIS_RUN ||--o{ SCENARIO : "produces"
    ANALYSIS_RUN ||--o{ FORECAST : "produces"
    ANALYSIS_RUN ||--o{ ANALYTICAL_REPORT : "produces"
    EVENT_CLUSTER ||--o{ SCENARIO : "about"
    SCENARIO ||--o{ FORECAST : "yields"
```

## Таблица сущностей

| Сущность (§10) | Таблица SignalFlow | Назначение | Ключевой инвариант |
|---|---|---|---|
| Source | `sources` | Реестр источников, 3 группы (`SourceGroup`) | группа обязательна; GDELT/MediaCloud НЕ здесь (§2.2) |
| — (§3) | `source_domains` | M2M источник↔домен + способ определения | многодоменность (§3), не 1:1 |
| SourceProfile | `source_profiles` | Версионированный снэпшот надёжности | 3 раздельные метрики, не `trust_score` (§2.1) |
| SourceObservation | `source_observations` | Сырые точки наблюдений для профиля | `article_id` nullable (наблюдение может не привязываться к статье) |
| Article/Publication | `articles` | Публикация | `event_time`/`published_at`/`ingested_at` раздельно (§2.1) |
| CanonicalSource | `canonical_sources` | Разрешённый первоисточник | provenance-якорь для цепочки перепечаток |
| Domain | `domains` | Аналитический домен (конфигурация, не enum) | `config` JSONB — пороги cascade, веса clustering |
| Topic | `topics` | Тема в рамках домена | multi-label через `article_topics` |
| Entity | `entities` | NER-сущность | `canonical_key` unique — алиасинг на уровне данных |
| — (§3) | `article_domains` | Per-domain результат раннего domain gate | §3 — не единый `domain_gate_passed`/`domain_determination_method` на статье (см. Amendments Phase 3) |
| ArticleTopic | `article_topics` | M2M статья↔тема | §6 — не единичный `topic_id` |
| — | `article_entities` | M2M статья↔сущность | `mention_count`, не просто факт наличия |
| ArticleClusterMembership | `article_cluster_memberships` | M2M статья↔кластер | §6 — не единичный `cluster_id` |
| EventCluster | `event_clusters` | Кластер события | scoped к домену |
| ClusterRelation/TemporalLink | `cluster_relations` | Связи между кластерами | см. "Отличия от §10" ниже |
| — | `cluster_history` | Аудит изменений кластера | обязателен по §6 ("история изменений") |
| ArgumentNode | `argument_nodes` | Узел аргументационного графа | привязан к кластеру |
| ArgumentEdge | `argument_edges` | Связь между узлами | supports/contradicts/qualifies |
| Evidence | `evidence` | Обоснование узла конкретной статьёй | даёт LLM путь к first-party material (§1.2 п.6) |
| RelevanceDecision | `relevance_decisions` | Решение каскада, ровно 3 группы | domain/topic-scoped, история через `superseded_by_id` |
| AnalysisRun | `analysis_runs` | Запуск scheduled-анализа | версионирует snapshot/модели/промпты (§7.2) |
| LLMCall | `llm_calls` | Один вызов LLM (triage или heavy) | `cache_key` = модель+промпт+вход (§12) |
| Scenario | `scenarios` | Сценарий развития событий | `criticism`/`plausibility_score` от этапа critic |
| Forecast | `forecasts` | Прогноз из сценария | привязан и к `scenario_id`, и к `analysis_run_id` |
| AnalyticalReport | `analytical_reports` | Итоговый/промежуточный отчёт | `report_type` различает storyline/final/... |

## Отличия от буквального списка §10 (с обоснованием)

§10 ТЗ прямо разрешает переименования "при обосновании". Два сознательных
отличия:

1. **`ClusterRelation` вместо раздельных `ClusterRelation` + `TemporalLink`.**
   §10 даёт их как одну строку "ClusterRelation/TemporalLink" (через слэш) —
   сама формулировка ТЗ не требует двух таблиц. Cross-day/temporal связи
   (этап 8 pipeline) и merge/split-кандидаты (этап 6/7) — структурно
   одинаковы: направленная пара кластеров + тип связи + confidence + reason.
   `ClusterRelationType` enum (`continuation`, `merge_candidate`,
   `split_candidate`, `related`) различает их семантически без дублирования
   схемы двух таблиц с одинаковым набором колонок.

2. **`Article` вместо "Article/Publication".** Чисто номенклатурное
   упрощение, без семантического отличия от §10.

## Provenance и цепочка перепечаток (§2.1)

`Article.reposted_from_article_id` — однонаправленная ссылка "от какой
статьи перепечатано", образующая цепочку, которую можно пройти рекурсивным
запросом. `CanonicalSource.primary_article_id` — итоговый разрешённый
первоисточник для группы статей с одним `canonical_url`. Отдельной
join-таблицы "цепочка перепечаток" не требуется — цепочка восстанавливается
обходом `reposted_from_article_id`.

`uq_article_source_url` (source_id, url) — это **idempotency guard** против
повторной постановки в очередь той же пары (источник, URL), а НЕ
дедупликация между разными источниками. Межисточниковая дедупликация —
обязанность этапа 3 pipeline (canonical URL resolution + content_hash +
simhash), populate'ящего `canonical_source_id`.

## История и версионирование

- `RelevanceDecision.superseded_by_id` — self-reference, старое решение не
  удаляется и не перезаписывается при пересчёте (§5.2 "сохраняй... историю
  изменения решения").
- `ClusterHistory` — отдельная append-only таблица (`before_snapshot`/
  `after_snapshot` JSONB), а не версионирование строк `EventCluster` —
  потому что изменения кластера (merge/split/relabel) меняют состав
  `ArticleClusterMembership` сразу у многих строк, снимок "до/после"
  компактнее, чем версионирование каждой M2M-строки отдельно.
- `AnalysisRun` + `LLMCall.cache_key` — версионирование на уровне запуска и
  отдельного вызова одновременно: `AnalysisRun` фиксирует конфигурацию
  всего запуска (`model_versions`, `prompt_versions`, `config_version`),
  `LLMCall.cache_key` даёт детерминированный ключ кэша для одного вызова.
  Это прямо закрывает находку Phase 0: SPEKTR's `decision_cache.py` строил
  ключ как `hash(domain + raw_key)` **без** модели/версии промпта — риск
  "смена модели молча использует старые решения" (§12).

## Qdrant: соответствие коллекций сущностям Postgres

Postgres — source of truth; Qdrant хранит только векторы, восстановимые из
текста (§10). Design Phase 1 закрепляет:

- Одна коллекция `signalflow_articles`: point id = `Article.id` (UUID),
  payload — `domain_id`, `topic_ids` (на момент индексации), `published_at`
  для source-restricted retrieval (по образцу Pugach's `qdrant_index.py`,
  `reuse`-кандидат) и metadata-фильтрации.
- Идентификатор embedding-модели и размерность хранятся в самой коллекции
  (`__signalflow_embedding_model__` маркер, уже реализовано в
  `vectorstore/qdrant_client.ensure_collection`), не отдельной таблицей
  Postgres — избегает рассинхронизации "что говорит Postgres" vs "что
  реально в Qdrant".
- Векторы кластеров **не хранятся отдельно**: сходство на уровне кластера
  (для merge/split-кандидатов) вычисляется агрегацией векторов
  статей-членов на момент запроса, а не предвычисленным центроидом —
  отсутствие второй сущности, которую нужно инвалидировать при каждом
  изменении membership (§13: "не добавляй сложную инфраструктуру без
  причины"). Пересмотреть, если профилирование Phase 5 покажет, что
  агрегация на запрос — узкое место.

## Известные ограничения схемы (сознательно оставлены на Phase 1)

- `RelevanceDecision.domain_id`/`topic_id` оба nullable — приложение должно
  поддерживать инвариант "topic.domain_id == decision.domain_id, если оба
  заданы" само; на уровне БД это не проверяется constraint'ом/триггером
  в v1 (не обосновано нагрузкой/риском настолько, чтобы усложнять схему
  сейчас — пересмотреть, если на практике возникнет дрейф).
- `ClusterRelation` не имеет `UniqueConstraint` на
  `(from_cluster_id, to_cluster_id, relation_type)` — повторная вставка той
  же связи — ответственность бизнес-логики Phase 5 (upsert-по-факту), не
  БД. Основание то же: нет данных, что без constraint'а возникнут реальные
  дубли, добавление "на всякий случай" не обосновано.

## Amendments, применённые в Phase 3

Реализация ingestion (Phase 3, §13 "универсальный Source Registry") вскрыла
два реальных несоответствия провизорной схемы, не замеченные при разборе
Phase 1 — оба исправлены сразу, по той же логике "дёшево и реально
обосновано" (§18: "если возникает неоднозначность, которую можно разрешить
анализом кода... сделай такую проверку самостоятельно"):

1. **`Article.domain_determination_method`/`domain_gate_passed` → таблица
   `article_domains`.** Одна пара столбцов на статье предполагает ровно один
   результат gate на статью, но §3 прямо требует: "источник может быть
   связан с несколькими доменами" — значит и gate должен давать результат
   per (article, domain), а не один раз на статью. Реализация domain gate
   (`ingestion/domain_gate.py`) немедленно натолкнулась на эту
   невозможность и была исправлена заменой на M2M-таблицу `article_domains`
   (article_id, domain_id, determination_method, passed, confidence),
   зеркалирующую уже существующий паттерн `article_topics`/
   `article_cluster_memberships`. Миграция
   `2a45dfe17cda_phase_3_per_domain_gate_result_source_.py`.
2. **`Source.key`.** `Domain`/`Topic` уже имели стабильный человекочитаемый
   `key` для конфигурационно-управляемого upsert, у `Source` его не было —
   пропуск согласованности, обнаруженный при реализации идемпотентной
   загрузки `config/sources.yaml` (`ingestion/config_loader.py`:
   "повторный запуск этапа не должен создавать дубли", §4). Добавлен
   `Source.key` (unique), той же миграцией.

Также при реализации обнаружено, что `canonical_sources.primary_article_id`
(FK с `use_alter=True` для разрыва циклической зависимости) был объявлен в
модели с Phase 2, но **никогда не применялся к БД** — предыдущие
автогенерации молча не включали его (unnamed constraint). Той же миграцией
Phase 3 FK наконец создан с явным именем
(`fk_canonical_sources_primary_article_id`).

## Amendments, применённые в Phase 1

Разбор выше нашёл один реальный дефект, достаточно дешёвый, чтобы исправить
сразу, а не откладывать: `RelevanceDecision` с `domain_id IS NULL AND
topic_id IS NULL` противоречит §5.2 ("Решение должно учитывать контекст
конкретного домена/темы") — такая запись не имеет контекста вовсе. Добавлен
`CHECK (domain_id IS NOT NULL OR topic_id IS NOT NULL)` через новую Alembic-
миграцию (см. `alembic/versions/`, миграция после
`ad30db626a2e_initial_schema`). Остальная схема Phase 2 проверена против
ТЗ и находок Phase 0 и оставлена без изменений — текущая форма уже
соответствует требованиям многодоменности, multi-label/multi-cluster,
раздельных метрик надёжности и истории решений.
