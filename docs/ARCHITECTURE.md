# SignalFlow — Architecture (Phase 1)

Этот документ формализует архитектуру, которая в Phase 2 была реализована
как рабочий, но непроверенный "провизорный" фундамент (см.
`docs/IMPLEMENTATION_LOG.md`, запись Phase 0+2). Решения ниже обоснованы
находками `docs/SOURCE_INVENTORY.md` и ADR-ами в `docs/DECISIONS.md`, на
которые этот документ ссылается, а не повторяет аргументацию.

## 1. Назначение и границы

SignalFlow собирает, обрабатывает и анализирует сигналы из трёх групп
источников (§2.1 ТЗ), определяет домен и релевантность до дорогой обработки,
строит multi-label/multi-cluster картину событий и дважды в сутки прогоняет
большую LLM по подготовленному аналитическому снэпшоту, а не по сырому
потоку (§7).

Платформа не является:
- механическим объединением SPEKTR и Mooving Pugach (§0 ТЗ);
- системой, где LLM видит весь сырой поток;
- системой с единственным `trust_score` на источник.

## 2. Системный контекст

```
┌──────────────────┐   ┌─────────────────────┐   ┌──────────────────┐
│ Official sources │   │ Aggregators +        │   │ Agent network     │
│ (gov/ведомства)   │   │ Telegram channels    │   │ (блоги, обзор.)   │
└─────────┬─────────┘   └──────────┬───────────┘   └─────────┬─────────┘
          │                        │                          │
          └────────────────────────┼──────────────────────────┘
                                    ▼
                        ┌───────────────────────┐
                        │   SignalFlow platform  │
                        │  (api / worker /       │
                        │   analysis-worker)     │
                        └───────────┬────────────┘
                                    │ HTTP (configurable URL)
                                    ▼
                        ┌───────────────────────┐
                        │   Ollama (внешний,     │     GDELT / MediaCloud
                        │   не в compose, §8.1)  │     — исторический контекст
                        └───────────────────────┘     (§2.2, не операционный
                                                        источник)
```

Operator/analyst взаимодействует через API и (с Phase 7) минимальный
dashboard. Ollama — внешний, отдельно управляемый runtime (ADR-0003),
никогда не часть `docker-compose.yml` этого проекта.

## 3. Процессы и деплой (ADR-0001)

Один кодовый пакет `src/signalflow`, три процесса из одного образа:

| Процесс | Команда (пример) | Отвечает за | Профиль нагрузки |
|---|---|---|---|
| `api` | `uvicorn signalflow.main:app` | HTTP API, `/health`, `/ready`, dashboard (Phase 7) | запрос/ответ, без тяжёлых вычислений |
| `worker` | (Phase 3+) APScheduler-процесс | ingestion per-source, processing pipeline (этапы 2–9 §4), Triage LLM | частый, лёгкий/средний, латентность важна |
| `analysis-worker` | (Phase 6) APScheduler-процесс, 2×/сутки | scheduled heavy analysis (§7.2) | редкий, GPU-тяжёлый, долгий |

`docker-compose.yml` Phase 2 поднимает `postgres`, `qdrant`, `app` (= `api`);
`worker`/`analysis-worker` добавляются как сервисы в Phase 3/6 соответственно
по мере реализации — не раньше, т.к. запуск пустых процессов без бизнес-логики
не несёт ценности (§18: "не добавляй сложную инфраструктуру без причины").

## 4. Модули внутри пакета

Границы модулей и их контракты (все уже существуют как пакеты с
docstring-заглушками после Phase 2; реализация — по фазам ниже):

| Модуль | Контракт | Фаза реализации |
|---|---|---|
| `core` | конфигурация (`Settings`), без бизнес-логики | 2 (готово) |
| `db` | ORM-модели, engine/session, миграции | 2 (готово, этот документ формализует) |
| `observability` | structured logging (готово), OTel traces/metrics (ADR-0008) | 2 (logging) / 7 (traces/metrics) |
| `ingestion` | Source Registry (config-driven), adapters (RSS, Telegram HTML mirror), domain gate (ADR-0009) | 3 (готово) |
| `processing` | нормализация, canonical URL, hashing/SimHash, feature extraction | 4 |
| `classification` | cascade relevance engine (ADR-0010), Triage LLM вызов | 4 |
| `clustering` | event clustering, membership, temporal links, история | 5 |
| `argument_graph` | ArgumentNode/Edge/Evidence построение из кластеров | 5 |
| `llm_gateway` | `LLMProvider` protocol (готово), `OllamaProvider` (готово), model manager/GPU queue (ADR-0006) | 2 (интерфейс) / 6 (manager) |
| `vectorstore` | Qdrant adapter, collection/mismatch guard (готово) | 2 (готово) |
| `scheduler` | APScheduler wiring для `worker`/`analysis-worker` (ADR-0007) | 3 / 6 |
| `api` | FastAPI routes, DI (готово для health/ready) | 2 (база) / 7 (полный dashboard) |

Правило границ: модуль нижнего уровня (`db`, `vectorstore`, `llm_gateway`)
не импортирует модуль верхнего уровня (`classification`, `clustering`).
`api` зависит от всех через `Depends()`, никогда наоборот. Это будет
проверяться по факту отсутствия обратных импортов, как подтверждено у
Pugach (DIS/MapForge без кросс-импортов — образец для подражания, не
случайность).

## 5. Поток данных (детали — `docs/PIPELINE.md`)

Ровно порядок §4 ТЗ, с двумя поясняющими врезками, которые прямо требует
§1.2 ТЗ:

1. Domain gate (early, cheap) — **отдельно** от cascade relevance (ADR-0009).
2. Cascade relevance (этап 5) выполняется **до** кластеризации (этап 7),
   никогда наоборот — явное предупреждение §1.2 ТЗ п.4.

## 6. Хранилища

PostgreSQL — source of truth (все 25 таблиц Phase 2, детали —
`docs/DATA_MODEL.md`). Qdrant — единственный векторный индекс, восстанавливаемый
из Postgres. Решение и альтернативы — ADR-0002.

## 7. LLM и модели

`LLMProvider` protocol изолирует бизнес-логику от Ollama SDK (ADR-0003).
Профили `triage`/`fast`/`heavy`/`embedding` конфигурируются без дефолтного
тега (ADR-0004). Эмбеддинги — единый способ через Ollama (ADR-0005). GPU/VRAM
— централизованный model manager с per-GPU учётом (ADR-0006, Phase 6).

## 8. Observability (cross-cutting, ADR-0008)

Trace context проходит через весь путь: `ingestion → parsing → features →
relevance decision → clustering → llm_gateway → scheduled analysis → report`
(буквально список §14 ТЗ). Каждый pipeline-этап — отдельный span с общим
`trace_id`, передаваемым через JSONB-поля `metadata`/`signals`/`input_ref`
там, где обработка асинхронна и пересекает границы процессов (`worker` →
`analysis-worker` через `AnalysisRun.input_snapshot_ref`).

Метрики (Prometheus, Phase 7): объём публикаций по источнику/этапу, latency
по источникам и этапам, доля YES/NO/GRAY_ZONE, LLM latency/token usage, queue
depth, retries, cache hits, GPU utilization/VRAM, длительность scheduled
runs, возраст последних данных по источнику (staleness) — буквально список
§14 ТЗ, без расширений "на всякий случай".

## 9. Безопасность и эксплуатационные ограничения, перенесённые из Phase 0

- Исходные репозитории (SPEKTR, Pugach) остаются read-only источниками;
  SignalFlow не инициализируется внутри них (подтверждено Phase 0/2).
- `.env` никогда не коммитится; `.env.example` содержит только имена
  переменных (Phase 2, подтверждено `.gitignore`).
- Секреты не выводятся в логи/документацию ни на одном этапе (Phase 0
  инвентаризация прочитала `.env.example`/конфиги, не `.env`).

## 10. Открытые риски и отложенные решения

- **Dashboard-технология** (Phase 7): SPEKTR's FastAPI+Jinja dashboard —
  рабочий, тестируемый референс (`adapt`-кандидат), но содержит
  `dashboard_password: str = "admin"` как default (подтверждённый дефект,
  §12) — такого default в SignalFlow быть не должно. React-стек Pugach
  (`frontend/`) технологически пригоден как референс, но специфичен под
  геокарты. Решение откладывается до Phase 7, когда известен точный объём
  UI-функциональности (§19 п.11).
- **Per-GPU VRAM лимиты** (ADR-0006) требуют измерения на целевой машине —
  не предполагаются заранее.
- **pgvector** — отклонено сейчас (ADR-0002); если объём/нагрузка Qdrant
  окажутся проблемой, пересмотр потребует новой ADR, а не тихого добавления.
- **Исторические данные** (§2.2, DeepStateMap/VIINA/UCDP у Pugach) — лицензии
  не проверены (Phase 0 находка); архитектурно это слой historical-context,
  отдельный от трёх операционных групп источников, но интеграция — Phase 8.
