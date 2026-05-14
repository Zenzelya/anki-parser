# Parser Service

## Purpose

FastAPI-сервис: парсит страницы de.wiktionary.org и возвращает структурированные лингвистические данные. Работает как BullMQ-воркер (очередь `parse:jobs`) и отдаёт результаты в очередь `parse:results`.

## Data Flow

```
BullMQ Queue: parse:jobs
  { word_id, lemma, language, translation_langs, homonym_index, raw_html? }
            │
     worker.py (concurrency=5)
            │
            ├─ raw_html есть  → пропустить scraper
            ├─ raw_html нет   → scraper.fetch_page() → Wiktionary HTTP
            │
            ├─ parser.parse()  → WordStatic + WordDynamic
            ├─ validator.validate() → errors list
            │
            └─ producer.send_result()
                    │
          BullMQ Queue: parse:results
          { word_id, raw_html, static, dynamic, validation_errors }
```

## HTTP Endpoints

| Method | Path     | Description                             |
|--------|----------|-----------------------------------------|
| GET    | /health  | Health check                            |
| GET    | /parse   | Debug: parse a word synchronously       |

```
GET /parse?lemma=fahren&language=de&translation_langs=ru,en&homonym_index=0
```

## Structure

```
parser/
├── main.py                        # FastAPI app + lifespan (starts worker)
├── worker.py                      # BullMQ Worker process function
├── producer.py                    # BullMQ Queue → parse:results
├── config.py                      # Settings via pydantic-settings
├── requirements.txt
└── modules/
    └── wiktionary/
        ├── scraper.py             # httpx → raw HTML
        ├── parser.py              # BS4/lxml → WordStatic + WordDynamic
        ├── validator.py           # Structural validation → errors list
        └── schemas.py             # All Pydantic models
```

## Error Handling

| Scenario             | Behaviour                                              |
|----------------------|--------------------------------------------------------|
| Network timeout      | Raise → BullMQ retries ×3                             |
| Page not found (404) | Soft fail: result with `validation_errors: [NOT_FOUND]`|
| Parse error          | Soft fail: result with `validation_errors: [PARSE_ERROR]`|
| Validation errors    | Complete job, errors in `validation_errors` list       |

## Configuration

| Env var               | Default | Description              |
|-----------------------|---------|--------------------------|
| `REDIS_HOST`          | `redis` | BullMQ broker            |
| `REDIS_PORT`          | `6379`  | BullMQ broker port       |
| `WORKER_CONCURRENCY`  | `5`     | Parallel jobs            |
| `HTTP_TIMEOUT`        | `30.0`  | Wiktionary request (sec) |
| `HTTP_PORT`           | `8000`  | FastAPI port             |
