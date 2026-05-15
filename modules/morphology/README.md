# Morphology module

Анализирует словоформы: возвращает лемму, UPOS-тег и грамматические признаки.
Используется Python-воркером (`morphology_worker.py`) через BullMQ-очередь `lemma-analysis-jobs`.

---

## Архитектура

### Цепочка анализаторов (для немецкого)

```
Входное слово
    │
    ▼
① dwdsmor  ──────── найдено ──▶  лемма + UPOS + morphfeats
    │ не найдено
    ▼
② Lookup index ──── найдено ──▶  лемма + UPOS (из корпуса предложений, контекстно-точный)
    │ не найдено
    ▼
③ spaCy single-word ── найдено ──▶  лемма + UPOS (fallback, без контекста)
    │ не найдено
    ▼
    error: no_analysis
```

| Ступень | Инструмент | Сильные стороны | Слабые стороны |
|---------|-----------|-----------------|----------------|
| 1 | dwdsmor 0.18 `open` | Полные морфопризнаки (падеж, время, …) | Ограниченный словарь `open`-издания |
| 2 | spaCy lookup index | Контекстно-точный POS (nach → ADP, не VERB) | Не покрывает редкие слова |
| 3 | spaCy single-word | Покрывает всё | POS без контекста — часто ошибки для функциональных слов |

---

## Файлы

```
parser/
├── build_index.py                          # CLI для построения lookup index
├── morphology_worker.py                    # BullMQ-воркер (слушает очередь)
│
├── modules/morphology/
│   ├── README.md                           # этот файл
│   ├── __init__.py
│   ├── base.py                             # AbstractMorphologyAnalyzer (ABC)
│   ├── schemas.py                          # Pydantic-схемы payload / result
│   ├── registry.py                         # init() / get(lang) — загрузка анализаторов
│   ├── de.py                               # GermanAnalyzer
│   └── index_builder.py                    # логика построения lookup index
│
└── data/                                   # индексы (создаются build_index.py)
    └── de_spacy_index.json                 # lookup index для немецкого
```

### Lookup index — формат

`data/de_spacy_index.json` — плоский JSON, ключ = словоформа:

```json
{
  "nach":  { "lemma": "nach",  "upos": "ADP",  "features": { "lang": "de", "source": "spacy", "tag": "APPR" }, "count": 47382 },
  "eine":  { "lemma": "ein",   "upos": "DET",  "features": { ... }, "count": 31201 },
  "laufe": { "lemma": "laufen","upos": "VERB", "features": { ... }, "count": 512 }
}
```

`count` — сколько раз словоформа встретилась в корпусе с этим леммой+UPOS.
При коллизии (одна форма → несколько POS) побеждает самый частый.

---

## Построение индекса

### Требования

```bash
# GPU (рекомендуется — RTX 4060 Ti):
pip install cupy-cuda12x

# Без GPU — cupy не нужен
```

### Запуск

```bash
# GPU (Ollama предоставляет CUDA 12 runtime):
LD_LIBRARY_PATH=/usr/local/lib/ollama/cuda_v12 \
  python build_index.py \
  --sentences=../backend/deu_news_2025_1M-sentences.txt \
  --lang=de \
  --gpu

# CPU only:
python build_index.py \
  --sentences=../backend/deu_news_2025_1M-sentences.txt \
  --lang=de \
  --cpu

# Быстрый тест на 50 000 предложений:
python build_index.py \
  --sentences=../backend/deu_news_2025_1M-sentences.txt \
  --lang=de \
  --max-sentences=50000

# Все опции:
python build_index.py --help
```

Скрипт выводит прогресс в реальном времени:

```
  [████████████████░░░░░░░░░░░░░░]  53.4%    534,000/1,000,000 sent  4,821 sent/s  189,043 forms  ETA 04m 52s
```

### Из backend (npm):

```bash
# Запускает venv Python напрямую:
npm run dict:build-index
```

---

## Подключение индекса

В `parser/.env`:

```env
DE_LOOKUP_INDEX=data/de_spacy_index.json
```

Путь относительный — отсчитывается от `parser/` (рабочая директория воркера).
Абсолютный путь тоже работает.

---

## Добавление нового языка

1. Добавить модель в `index_builder.py → LANG_MODELS`:
   ```python
   LANG_MODELS = {
       "de": "de_zdl_lg",
       "ru": "ru_core_news_lg",  # ← новый
   }
   ```

2. Создать `modules/morphology/ru.py` с классом `RussianAnalyzer(AbstractMorphologyAnalyzer)`.

3. Зарегистрировать в `registry.py → _load()`:
   ```python
   from .ru import RussianAnalyzer
   _registry["ru"] = RussianAnalyzer(index_path=settings.ru_lookup_index)
   ```

4. Добавить `ru_lookup_index: str = ""` в `config.py → Settings`.

5. Построить индекс: `python build_index.py --sentences=ru_corpus.txt --lang=ru`.
