# anki-parser

Python-сервис для двух задач:
1. **Wiktionary parsing** — парсит HTML-страницы Wiktionary, извлекает значения, переводы, формы слов.
2. **Morphology analysis** — лемматизирует немецкие слова из частотного словаря (dwdsmor → lookup index → spaCy).

Запускается в Docker, обменивается с NestJS API через BullMQ (Redis).

---

## Пайплайн

```
NestJS API
    │
    ├── parse-jobs (BullMQ) ──────────▶ worker.py
    │                                       └── scraper → de.wiktionary.org
    │                                       └── parser  → WordStatic + WordDynamic
    │                                       └── результат → parse-results queue
    │
    └── lemma-analysis-jobs (BullMQ) ──▶ morphology_worker.py
                                             ├── ① dwdsmor       (FST, CPU-only)
                                             ├── ② lookup index  (644k форм, 94MB)
                                             └── ③ spaCy fallback (если модель есть)
                                         └── результат → lemma-analysis-results queue
```

---

## HTTP Endpoints

| Method | Path | Описание |
|--------|------|----------|
| GET | `/health` | Health check |
| GET | `/parse?lemma=fahren&language=de&translation_langs=ru,en` | Debug: синхронный парсинг |

---

## Переменные окружения

Файл `parser/.env`:

```env
REDIS_HOST=localhost          # redis (в Docker) или localhost (локально)
REDIS_PORT=6379
WORKER_CONCURRENCY=5
HTTP_TIMEOUT=30.0
DE_LOOKUP_INDEX=data/de_spacy_index.json
```

В Docker `REDIS_HOST=redis` прописан в `docker-compose.yml → environment`.

---

## Запуск

### Docker (основной)

```bash
docker compose up -d parser
docker compose logs -f parser
```

### Локально

```bash
cd parser
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
pip install de_zdl_lg      # опционально — tier-3 spaCy fallback (681MB)

uvicorn main:app --reload
```

---

## Структура

```
parser/
├── README.md
├── main.py                   FastAPI app, lifespan запускает оба воркера
├── worker.py                 воркер Wiktionary (parse-jobs)
├── morphology_worker.py      воркер морфологии (lemma-analysis-jobs)
├── producer.py               утилита ручной отправки задач (тест)
├── build_index.py            CLI: построение spaCy lookup-индекса
├── config.py                 Pydantic-settings
├── requirements.txt
│
├── data/
│   └── de_spacy_index.json   lookup-индекс (644k форм, 94MB) — не в git
│
└── modules/
    ├── wiktionary/
    │   ├── scraper.py        HTTP → raw HTML
    │   ├── parser.py         HTML → WordStatic + WordDynamic
    │   ├── validator.py      структурная валидация
    │   ├── languages/        language-specific логика (de.py, en.py)
    │   └── schemas/          Pydantic-схемы результатов
    │
    └── morphology/           README → modules/morphology/README.md
        ├── base.py
        ├── registry.py
        ├── schemas.py
        ├── de.py             GermanAnalyzer
        └── index_builder.py
```

---

## Построение lookup-индекса

Одноразовая операция. Нужен корпус предложений (`index\tsentence` или просто предложения).

```bash
cd parser

# GPU (RTX 4060 Ti):
pip install cupy-cuda12x
LD_LIBRARY_PATH=/usr/local/lib/ollama/cuda_v12:/usr/local/lib/ollama/mlx_cuda_v13 \
  python build_index.py \
  --sentences=../backend/deu_news_2025_1M-sentences.txt \
  --lang=de --gpu

# CPU:
python build_index.py --sentences=../backend/deu_news_2025_1M-sentences.txt --lang=de --cpu

# Тест (50k предложений):
python build_index.py --sentences=../backend/deu_news_2025_1M-sentences.txt --lang=de --max-sentences=50000
```

После — добавить в `parser/.env`:
```env
DE_LOOKUP_INDEX=data/de_spacy_index.json
```

Подробнее: [modules/morphology/README.md](modules/morphology/README.md)

---

## Обновление зависимостей в Docker

```bash
# Добавить пакет в requirements.txt, затем:
docker compose build parser
docker volume rm anki_anki-parser-venv
docker compose up -d parser
```

> Том `anki-parser-venv` хранит venv контейнера отдельно от хостового `parser/venv/`.
> После ребилда нужно пересоздать, чтобы новые пакеты установились.

---

## Обработка ошибок

| Сценарий | Поведение |
|----------|-----------|
| Network timeout | BullMQ retry ×3 |
| Wiktionary 404 | soft fail: `validation_errors: [NOT_FOUND]` |
| Parse error | soft fail: `validation_errors: [PARSE_ERROR]` |
| dwdsmor/spaCy нет | warning в логах, `error: no_analysis` в результате |
