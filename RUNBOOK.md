# RUNBOOK: DE↔RU словарь — пост-alignment шаги

Все команды запускаются из папки `anki/parser/` на хост-машине.
БД в Docker (`anki-postgres`), порт 5432 проброшен на хост.

---

## СТАТУС БД (актуально на 2026-05-15)

| | До дедупликации | После дедупликации |
|---|---|---|
| word_meanings | 342,391 | 100,553 ✓ |
| word_translations | 253,652 | 22,515 ⚠️ |
| DE-слов с переводами | 39,072 | 16,009 |

**Причина потери:** CASCADE DELETE снёс переводы прогонов 2 и 3 (2M–14M пар CCMatrix),
т.к. они указывали на дубликаты meaning-записей, а не на канонические.
**Нужно:** перезапустить alignment для 2M–14M (см. Шаг 1).

---

---

## Шаг 0 (ВЫПОЛНЕН): Дедупликация word_meanings

Дедупликация (удаление дублей word_meanings) запускалась в фоне.
Проверить — завершилась ли:

```bash
docker exec anki-postgres psql -U postgres -d anki -c \
  "SELECT COUNT(*) as total, COUNT(DISTINCT (word_id, definition)) as unique_combos FROM word_meanings;"
```

**Если `total` == `unique_combos` — дедупликация готова**, идём дальше.

**Если `total` > `unique_combos` — транзакция ещё работает.** Проверить:

```bash
docker exec anki-postgres psql -U postgres -d anki -c \
  "SELECT pid, state, now()-xact_start as duration FROM pg_stat_activity WHERE datname='anki' AND state != 'idle';"
```

Если есть активная транзакция дольше 30 минут — её можно завершить принудительно:

```bash
# Заменить <PID> на реальный PID из запроса выше
docker exec anki-postgres psql -U postgres -d anki -c "SELECT pg_terminate_backend(<PID>);"
```

После завершения (или убийства транзакции) — запустить дедупликацию снова:

```bash
docker exec anki-postgres psql -U postgres -d anki -c "
BEGIN;
DELETE FROM word_meanings
WHERE id NOT IN (
  SELECT DISTINCT ON (word_id, definition) id
  FROM word_meanings
  ORDER BY word_id, definition, created_at ASC
);
ALTER TABLE word_meanings ADD CONSTRAINT uq_word_meanings_word_definition UNIQUE (word_id, definition);
COMMIT;
SELECT COUNT(*) as итого FROM word_meanings;
"
```

**Ожидаемый результат:** ~100 000 строк (было ~342 000).

---

## Шаг 1: Восстановить переводы (реалignment 2M–14M)

**Почему нужно:** дедупликация через CASCADE удалила переводы прогонов 2 и 3 —
они указывали на дублированные meaning-записи, которые были удалены.
Теперь UNIQUE constraint на word_meanings работает, повторный прогон не создаст дублей.

**Важно — запускать чанками по 2M пар**, не одним большим запуском.
Скрипт пишет в БД одним коммитом в конце. Если остановить — прогресс текущего чанка теряется,
но завершённые чанки сохранены. Можно продолжить со следующего чанка.

```bash
mkdir -p logs

# Чанк 1 (2M–4M) — ~1 час
nohup python3 align_de_ru.py --skip-pairs 2000000 --max-pairs 2000000 > logs/realign_chunk1.log 2>&1 &
# Дождаться завершения: tail -f logs/realign_chunk1.log

# Чанк 2 (4M–6M)
nohup python3 align_de_ru.py --skip-pairs 4000000 --max-pairs 2000000 > logs/realign_chunk2.log 2>&1 &

# Чанк 3 (6M–8M)
nohup python3 align_de_ru.py --skip-pairs 6000000 --max-pairs 2000000 > logs/realign_chunk3.log 2>&1 &

# Чанк 4 (8M–10M)
nohup python3 align_de_ru.py --skip-pairs 8000000 --max-pairs 2000000 > logs/realign_chunk4.log 2>&1 &

# Чанк 5 (10M–12M)
nohup python3 align_de_ru.py --skip-pairs 10000000 --max-pairs 2000000 > logs/realign_chunk5.log 2>&1 &

# Чанк 6 (12M–14M)
nohup python3 align_de_ru.py --skip-pairs 12000000 --max-pairs 2000000 > logs/realign_chunk6.log 2>&1 &
```

Запускать по одному — дождаться завершения предыдущего, потом следующий.
Следить за прогрессом: `tail -f logs/realign_chunkN.log`

Проверить количество переводов после каждого чанка:
```bash
docker exec anki-postgres psql -U postgres -d anki -c \
  "SELECT COUNT(*) FROM word_translations;"
# После всех 6 чанков ожидаем: ~80,000–150,000
```

---

## Шаг 2: Фильтр стоп-слов

Удаляет из `word_translations` пары где RU-слово — местоимение/предлог/частица.
Это убирает шум типа `gehen → он`, `Haus → что`.

```bash
docker exec -i anki-postgres psql -U postgres -d anki < stop_words_filter.sql
```

**Ожидаемый вывод:** строка `Удалено переводов со стоп-словами:` и новое количество.

Проверить качество — посмотреть примеры после:

```bash
docker exec anki-postgres psql -U postgres -d anki -c "
SELECT w.lemma, array_agg(rw.lemma ORDER BY rw.frequency DESC) as translations
FROM words w
JOIN languages l ON l.id = w.language_id
JOIN word_meanings wm ON wm.word_id = w.id
JOIN word_translations wt ON wt.source_meaning_id = wm.id
JOIN word_meanings wm2 ON wm2.id = wt.target_meaning_id
JOIN words rw ON rw.id = wm2.word_id
JOIN languages lr ON lr.id = rw.language_id
WHERE l.iso_code = 'de' AND lr.iso_code = 'ru'
GROUP BY w.lemma
ORDER BY w.frequency DESC
LIMIT 20;
"
```

---

## Шаг 2: Установить Ollama и скачать модель

Если Ollama не установлен:

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

Скачать модель (~5GB, только один раз):

```bash
ollama pull qwen2.5:7b
```

Проверить что Ollama работает:

```bash
curl http://localhost:11434/api/generate \
  -d '{"model":"qwen2.5:8b","prompt":"Привет!","stream":false}' | python3 -m json.tool | grep response
```

---

## Шаг 3: Тестовый прогон LLM (100 слов)

Сначала посмотреть как выглядят промпты (без вызова LLM):

```bash
cd /home/xexo/Documents/projects/anki/parser
python generate_definitions.py --limit 5 --dry-run
```

Потом запустить настоящий тест на 100 слов:

```bash
python generate_definitions.py --limit 100
```

**Ожидаемый вывод:**
```
2025-xx-xx [INFO] DB connected. Loading words (offset=0, limit=100)...
2025-xx-xx [INFO] [1/100] gehen → идти пешком, передвигаться на ногах  (0.42 w/s, ETA 03m 46s)
2025-xx-xx [INFO] [2/100] Haus → строение для проживания или работы  (0.45 w/s, ETA 03m 31s)
...
2025-xx-xx [INFO] Готово: 100 ok, 0 ошибок за 03m 52s (25.8 слов/мин)
```

Скорость ~20-30 слов/мин — норма для 8B модели на 4060 Ti.

Проверить результат в БД:

```bash
docker exec anki-postgres psql -U postgres -d anki -c "
SELECT w.lemma, wm.definition
FROM words w
JOIN languages l ON l.id = w.language_id
JOIN word_meanings wm ON wm.word_id = w.id
WHERE l.iso_code = 'de' AND length(wm.definition) > 20
ORDER BY w.frequency DESC
LIMIT 20;
"
```

---

## Шаг 4: Ночные прогоны

Расчёт времени (при 25 слов/мин):
- 5000 слов = ~3.3 часа
- 7000 слов = ~4.7 часа

**Ночь 1 — топ 5000 слов (запустить перед сном):**

```bash
cd /home/xexo/Documents/projects/anki/parser
nohup python generate_definitions.py --offset 0 --limit 5000 > logs/gen_night1.log 2>&1 &
echo "PID: $!"
```

Следить за прогрессом (в другом терминале):

```bash
tail -f /home/xexo/Documents/projects/anki/parser/logs/gen_night1.log
```

**Ночь 2 — следующие 5000:**

```bash
nohup python generate_definitions.py --offset 5000 --limit 5000 > logs/gen_night2.log 2>&1 &
echo "PID: $!"
```

**Ночь 3 (если нужно):**

```bash
nohup python generate_definitions.py --offset 10000 --limit 5000 > logs/gen_night3.log 2>&1 &
```

Убедиться что папка для логов существует:

```bash
mkdir -p /home/xexo/Documents/projects/anki/parser/logs
```

---

## Шаг 5: Проверка итогов

Сколько слов получили определения:

```bash
docker exec anki-postgres psql -U postgres -d anki -c "
SELECT
  COUNT(*) FILTER (WHERE length(wm.definition) > 20) as with_llm_definition,
  COUNT(*) FILTER (WHERE length(wm.definition) <= 20 OR wm.definition IS NULL) as without,
  COUNT(*) as total
FROM words w
JOIN languages l ON l.id = w.language_id
LEFT JOIN word_meanings wm ON wm.word_id = w.id
WHERE l.iso_code = 'de';
"
```

---

## Справка: полезные команды

```bash
# Количество DE/RU слов в БД
docker exec anki-postgres psql -U postgres -d anki -c \
  "SELECT l.iso_code, COUNT(*) FROM words w JOIN languages l ON l.id=w.language_id GROUP BY l.iso_code;"

# Количество переводов
docker exec anki-postgres psql -U postgres -d anki -c \
  "SELECT COUNT(*) FROM word_translations;"

# Убить зависший процесс generate_definitions.py
pkill -f generate_definitions.py

# Посмотреть статус фонового процесса
jobs -l
```
Утром проверишь:
tail -20 logs/realign_all.log
docker exec anki-postgres psql -U postgres -d anki -c "SELECT COUNT(*) FROM word_translations;"