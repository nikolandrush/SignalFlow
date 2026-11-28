# SignalFlow — Pipeline (Phase 1)

Порядок этапов — буквально §4 ТЗ. §1.2 ТЗ п.2 и п.4 прямо предупреждают не
путать порядок: domain gate — отдельно от cascade relevance, а cascade
relevance выполняется **до** кластеризации. Таблица ниже фиксирует это явно
как контракт, а не как побочное следствие нумерации.

Для каждого этапа: модуль-владелец, вход, выход, правило идемпотентности
(§4: "повторный запуск этапа не должен создавать дубли и повреждать уже
накопленные данные"), связанные решения.

## 1. Source ingestion + domain filtering

- **Модуль:** `ingestion` (adapters per source), domain gate — ADR-0009.
- **Вход:** конфигурация `Source`/`SourceDomain` (ручное сопоставление домена
  по странице/каналу) ИЛИ лёгкая модель/правило, если домен заранее неизвестен.
- **Выход:** строка `Article` (`source_id`, `url`, `ingested_at`) + одна
  строка `ArticleDomain` на каждый домен, который gate рассмотрел
  (`article_id`, `domain_id`, `determination_method`, `passed`,
  `confidence` — per-domain, не единый флаг на статье, см.
  `docs/DATA_MODEL.md` Amendments Phase 3). Статья без ни одной
  `ArticleDomain.passed = true` сохраняется (для аудита/метрик возраста
  источника, §14), но **не** передаётся на этап 5+ для соответствующего
  домена.
- **Идемпотентность:** `uq_article_source_url` (source_id, url) — повторный
  pull того же URL от того же источника не создаёт вторую строку. Это
  guard против повторной постановки в очередь, а не дедупликация между
  источниками (та — этап 3).
- **Многодоменность:** один `Source` может иметь несколько строк
  `SourceDomain` (§3 — не "один источник — один домен").

## 2. Normalization, извлечение контента и метаданных

- **Модуль:** `processing`.
- **Вход:** `Article.content` (сырой HTML/текст от адаптера).
- **Выход:** нормализованный `content`, `title`, `language`, `published_at`
  (если извлекаем из метаданных страницы), event_time если явно указан
  источником.
- **Идемпотентность:** чистая функция от входного контента — повторный
  прогон даёт тот же результат, перезаписывает поля той же строки `Article`,
  не создаёт новую.

## 3. Canonical URL / первоисточник, hashing, дедупликация

- **Модуль:** `processing`.
- **Вход:** нормализованный URL + контент всех `Article` с одинаковым/похожим
  контентом (возможно с разных `source_id`).
- **Выход:** `CanonicalSource` (создаётся или находится по `canonical_url`),
  `Article.canonical_source_id`, `Article.reposted_from_article_id` (цепочка
  перепечаток — §2.1 provenance), `content_hash`, `simhash`.
- **Идемпотентность:** `canonical_url` — `unique`; повторный прогон на той же
  статье находит существующий `CanonicalSource`, не создаёт дубль.
  SPEKTR's `url_normalizer.py` **не закрывает** эту задачу (вердикт
  инвентаризации: `reject/rewrite` — только `scheme://netloc/path` без
  resolution редиректов и tracking-параметров) — реализуется заново в
  Phase 4, SimHash-часть (`src/dedup/similarity.py`) переиспользуется
  (`reuse`).

## 4. Feature extraction

- **Модуль:** `processing` (NER, embeddings) + `classification` (keywords/rules
  как один из входов `SignalBundle`, ADR-0010).
- **Вход:** нормализованный `Article`.
- **Выход:** `ArticleEntity[]` (NER), вектор в Qdrant (embedding), промежуточный
  `SignalBundle` (не персистентная таблица — передаётся напрямую в этап 5
  в рамках одной обработки; при необходимости диагностики сохраняется в
  `RelevanceDecision.signals` как результат, не как отдельная сущность).
- **Идемпотентность:** NER/embedding — детерминированные функции контента;
  повторный прогон с тем же `model_version` не создаёт дублирующие
  `ArticleEntity` (`uq` на article_id+entity_id, счётчик `mention_count`
  обновляется, а не дублируется).

## 5. Cascade decision-making — три группы релевантности

- **Модуль:** `classification` (ADR-0010).
- **Вход:** `SignalBundle` с этапа 4 + `Domain.config`/`Topic.config`
  (пороги) + `SourceProfile` (reliability/latency/corroboration).
- **Выход:** `RelevanceDecision` (per domain/topic context). Для GRAY_ZONE —
  вызов Triage LLM (`LLMCall` с `model_profile=triage`), результат
  записывается в `RelevanceDecision.triage_llm_call_id`.
- **Правило:** ни один сигнал не решает самостоятельно (§5.1). Технические
  сбои (например, Qdrant недоступен) — `Article.processing_status = error`,
  никогда `HIGH_CONFIDENCE_NO` (§5.2, уже закодировано раздельными enum).
- **Идемпотентность:** повторный прогон с тем же `rules_version`+
  `model_version` на материале без изменений не создаёт новую активную
  запись — новая `RelevanceDecision` создаётся только если решение
  действительно меняется (новый rules_version/signals), старая помечается
  через `superseded_by_id`, история не теряется.
- **Контекст:** решение per (domain, topic) — NO по одной теме не уничтожает
  релевантность по другой теме того же `Article` (§5.2).

## 6. Multi-label classification и назначение тематик

- **Модуль:** `classification`.
- **Вход:** `Article`, прошедший этап 5 с `decision = HIGH_CONFIDENCE_YES`
  (per topic context).
- **Выход:** `ArticleTopic[]` (many-to-many, несколько тем на публикацию,
  §6).
- **Идемпотентность:** `uq(article_id, topic_id)` — повторное присвоение той
  же темы обновляет `confidence`, не дублирует строку.

## 7. Event clustering, многокластерные связи

- **Модуль:** `clustering`.
- **Вход:** `Article` + `ArticleTopic` + `ArticleEntity` + embedding-вектор.
- **Выход:** `EventCluster` (новый или существующий), `ArticleClusterMembership`
  (many-to-many, `score_breakdown` = {embedding, entity, topic} компоненты
  конфигурируемой формулы `0.5/0.3/0.2` — baseline из SPEKTR
  `src/clustering/similarity.py`, подтверждённый `adapt`-кандидат; веса —
  конфигурация `Domain.config`, не константы кода, §6).
- **Идемпотентность:** `uq(article_id, cluster_id)`. Повторный прогон
  пересчитывает `membership_score` для уже существующей пары, не создаёт
  вторую.
- **Важно (§1.2 п.4 ТЗ):** этот этап строго **после** этапа 5. Cascade
  relevance никогда не выполняется "за компанию" внутри clustering-кода.

## 8. Cross-day / temporal linking, trends

- **Модуль:** `clustering`.
- **Вход:** пары/группы `EventCluster` из разных дней.
- **Выход:** `ClusterRelation` (continuation/merge_candidate/split_candidate/
  related — объединяет "ClusterRelation/TemporalLink" из §10 ТЗ в одну
  таблицу с типом связи, см. `docs/DATA_MODEL.md` п. "Отличия от §10"),
  `ClusterHistory` при фактическом изменении кластера.
- **Идемпотентность:** связи с одинаковым `(from_cluster_id, to_cluster_id,
  relation_type)` не дублируются на уровне бизнес-логики (constraint на
  уровне БД не наложен в Phase 1 — см. `docs/DATA_MODEL.md`, "Известные
  ограничения").

## 9. Argument & evidence mapping

- **Модуль:** `argument_graph`.
- **Вход:** `EventCluster` + его `Article[]` (через membership).
- **Выход:** `ArgumentNode` (claim/evidence/counter_claim),
  `ArgumentEdge` (supports/contradicts/qualifies), `Evidence` (привязка к
  конкретной статье — обеспечивает возможность LLM обратиться к
  публикации-основанию, §7.1/§1.2 п.6).
- **Идемпотентность:** ответственность Phase 5 — при перезапуске на том же
  кластере без новых публикаций не плодить дублирующиеся узлы (конкретная
  стратегия версионирования графа — решение Phase 5, не Phase 1).

## 10. Подготовка аналитического контекста для большой LLM

- **Модуль:** `llm_gateway` (сборка снэпшота) + `clustering`/`argument_graph`
  (источники данных).
- **Вход:** активные `EventCluster` домена + их `ArticleClusterMembership`,
  `ClusterRelation`, `ArgumentNode/Edge/Evidence`, `SourceProfile`.
- **Выход:** `AnalysisRun.input_snapshot_ref` (JSONB-ссылки на объекты, не
  копия сырого текста — §7.1: "не загружай весь архив сырых новостей").
  Repräsentative публикации включаются по ссылке (`article_id`), полный
  retrieval — по требованию конкретного шага анализа (ограниченный
  retrieval, §7.1 последний абзац).
- **Идемпотентность:** снэпшот — неизменяемый снимок на момент
  `AnalysisRun.started_at`; повторный Phase 6 запуск с тем же `AnalysisRun.id`
  не пересобирает снэпшот.

## 11. Scheduled deep analysis (большая LLM)

- **Модуль:** `llm_gateway` + `scheduler` (ADR-0007), выполняется в
  `analysis-worker` (ADR-0001).
- **Расписание:** `SIGNALFLOW_SCHEDULER_RUN_TIMES`, конфигурируемый timezone
  — никогда не зашито в код (§7, подтверждено образцом SPEKTR's
  `scheduler.py`, `reuse`-кандидат).
- **Подзадачи (§7.2, строго в этом порядке внутри одного `AnalysisRun`):**

  1. **Cluster verification** — вход: `EventCluster[]` снэпшота; выход:
     корректировки membership с записью в `ClusterHistory`
     (change_type="llm_cluster_verification").
  2. **Cluster summarization** — вход: скорректированные кластеры; выход:
     `EventCluster.summary`.
  3. **Storyline analysis** — вход: кластеры + `ClusterRelation`; выход:
     часть `AnalyticalReport` (report_type="storyline").
  4. **Argument analysis** — вход: `ArgumentNode/Edge/Evidence`; выход:
     обновления графа + заметки противоречий в `AnalyticalReport`.
  5. **Scenario generation** — вход: п.1–4; выход: `Scenario` (premises,
     claims). "Dense network" как вход — **не используется**: подтверждённо
     не существует как готовый артефакт (Phase 0, `src/forecasting/neural.py`
     — необученная MLP-заготовка, не pretrained-модель).
  6. **Scenario criticism** — вход: `Scenario`; выход:
     `Scenario.plausibility_score`, `Scenario.criticism`.
  7. **Forecasting & reporting** — вход: прошедшие criticism `Scenario`;
     выход: `Forecast` (statement, probability, rationale),
     `AnalyticalReport` (report_type="final").

  Каждый `LLMCall` внутри этих подзадач пишется с `analysis_run_id`,
  `model_profile=heavy`, `cache_key` (модель+версия промпта+вход, §12 —
  закрывает найденный дефект `decision_cache.py` SPEKTR, где модель не
  входила в ключ).

- **Идемпотентность всего запуска:** повторный запуск с тем же
  `input_snapshot_ref` и той же версией промптов/моделей должен давать
  кэш-попадания на уровне `LLMCall.cache_key`, а не повторные платные
  вызовы; воспроизводимость снэпшота проверяется тестом (§15: "запуск
  scheduled analysis и воспроизводимость его входного snapshot").

## Сквозное правило порядка (§1.2 ТЗ)

Domain gate (этап 1) ≠ Cascade relevance (этап 5) — разные механизмы, разные
таблицы (`Article.domain_*` vs `RelevanceDecision`), разные моменты
выполнения. Cascade relevance (этап 5) строго предшествует Event clustering
(этап 7) — ни один код в `clustering` не принимает решения о релевантности,
ни один код в `classification` не создаёт кластеры.
