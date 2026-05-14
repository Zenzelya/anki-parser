# Wiktionary Parser Module

Автономный сервис парсинга лингвистических данных из Wiktionary.

---

## Архитектура

```
modules/wiktionary/
├── parser.py          — точка входа, диспатчит по языку
├── scraper.py         — HTTP-запрос + дегидрация HTML
├── validator.py       — проверка полноты результата
├── schemas/
│   ├── base.py        — общие схемы (Translation, Example, WordStatic, ...)
│   └── de.py          — немецкие схемы (DeWordDynamic, FlexionVerbEntry, ...)
└── languages/
    ├── base.py        — утилиты парсинга (find_language_section, extract_ipa, ...)
    ├── de.py          — парсер de.wiktionary.org
    └── en.py          — парсер en.wiktionary.org (стаб)
```

### Поток данных

```
ParseJobPayload (BullMQ)
  → scraper.fetch_page()    — GET de.wiktionary.org/wiki/{lemma}, dehydrate HTML
  → parser.parse()          — get_language_parser(language).parse(html, ...)
  → validator.validate()    — список ошибок (пустой = OK)
  → ParseResult (BullMQ)
```

### Регистрация языков

Новый язык добавляется в `languages/__init__.py`:

```python
_REGISTRY = {
    "de": "modules.wiktionary.languages.de",
    "en": "modules.wiktionary.languages.en",
    # "fr": "modules.wiktionary.languages.fr",
}
```

### Дегидрация HTML

`scraper.dehydrate()` оставляет только `div.mw-parser-output` и удаляет:
- `<link>` метатеги
- кнопки редактирования (`.mw-editsection`)
- блоки сносок (`.mw-references-wrap`, `sup.reference`)
- `.catlinks`, `.printfooter`, `.noprint`, `.sistersitebox`

Результат: ~36% экономии объёма (310 KB → 198 KB для типичной страницы).

---

## Схемы ответов

### Общие схемы (`schemas/base.py`)

| Класс | Назначение |
|---|---|
| `ParseJobPayload` | Входное сообщение из очереди BullMQ |
| `WordStatic` | Лемма, язык, часть речи |
| `WordDynamicBase` | Общие поля: `ipa`, `audio_url`, `examples`, `translations`, `url` |
| `Translation` | `text` + опциональный `link` |
| `Example` | `de`, `ru`, `en` — все опциональные |
| `ParseResult` | Итоговый результат в очередь |

### Немецкие схемы (`schemas/de.py`)

`DeWordDynamic` наследует `WordDynamicBase` и добавляет поля по части речи.

#### Глагол (Verb)

| Поле | Тип | Описание |
|---|---|---|
| `verb_type` | `str \| None` | `"stark"`, `"schwach"`, `"Modalverb"` |
| `regularity` | `str \| None` | `"regelmäßig"`, `"unregelmäßig"` |
| `is_separable` | `bool \| None` | Является ли отделяемым |
| `prefix` | `str \| None` | Отделяемый префикс (`"ab"`, `"an"`, ...) |
| `auxiliary_verb` | `str \| None` | Вспомогательный глагол (`"haben"`, `"sein"`, `"haben, sein"`) |
| `reflexive` | `bool \| None` | Рефлексивный глагол |
| `reflexive_pronoun_case` | `str \| None` | Падеж рефлексивного местоимения (`"Akkusativ"`, `"Dativ"`) |
| `flexion` | `list[FlexionVerbEntry] \| None` | Спряжение (Präsens, Präteritum, Partizip II) |
| `imperative_forms` | `ImperativeForms \| None` | Формы повелительного наклонения |
| `konjunktiv_ii_forms` | `KonjunktivIIForms \| None` | Konjunktiv II по всем лицам |

##### FlexionVerbEntry

```json
{
  "pronoun": "ich",
  "full_form": "fahre",
  "root": "fahr",
  "termination": "e",
  "tense": "Präsens",
  "root_changed": false,
  "prefix": null,
  "infix": null,
  "auxiliary_verb": null,
  "is_principal_part": false,
  "html": "<span>fahre</span>"
}
```

##### ImperativeForms

Ключи: `du`, `ihr`, `wir`, `Sie`. Каждый — `ImperativeEntry { form, html }`.

##### KonjunktivIIForms

Ключи: `ich`, `du`, `er/sie/es`, `wir`, `ihr`, `Sie/sie`. Каждый — `KonjunktivIIEntry { form, html }`.

---

#### Существительное (Substantiv)

| Поле | Тип | Описание |
|---|---|---|
| `gender` | `str \| None` | `"maskulin"`, `"feminin"`, `"neutrum"` |
| `declension_type` | `str \| None` | `"stark"`, `"schwach"` |
| `genitiv_singular` | `str \| None` | Краткая форма (`"der Tasche"`, `"des Namens"`) |
| `plural` | `str \| None` | Форма множественного числа |
| `noun_flexion` | `FlexionNoun \| None` | Таблица склонения по падежам |

##### FlexionNoun

```json
{
  "Nominativ": {
    "singular": { "article": "die", "form": "Tasche", "html": "..." },
    "plural":   { "article": "die", "form": "Taschen", "html": "..." }
  },
  "Genitiv": { ... },
  "Dativ":   { ... },
  "Akkusativ": { ... }
}
```

---

#### Прилагательное / Наречие (Adjektiv / Adverb)

| Поле | Тип | Описание |
|---|---|---|
| `is_comparable` | `bool \| None` | Имеет ли степени сравнения |
| `comparative_forms` | `ComparativeForms \| None` | Positiv / Komparativ / Superlativ |

##### ComparativeForms

```json
{
  "positiv":    { "form": "groß",      "html": "..." },
  "komparativ": { "form": "größer",    "html": "..." },
  "superlativ": { "form": "am größten","html": "..." }
}
```

---

#### Предлог (Präposition)

| Поле | Тип | Описание |
|---|---|---|
| `governed_case` | `list[str] \| None` | Управляемые падежи (`["Dativ"]`, `["Dativ", "Akkusativ"]`) |
| `is_wechselpräposition` | `bool \| None` | Вехсельпрепозиция (управляет Dativ и Akkusativ) |

---

#### Местоимение (Pronomen)

| Поле | Тип | Описание |
|---|---|---|
| `pronoun_type` | `str \| None` | `"Personalpronomen"`, `"Possessivpronomen"`, ... |
| `person` | `str \| None` | `"1"`, `"2"`, `"3"` |
| `number` | `str \| None` | `"Singular"`, `"Plural"` |
| `pronoun_flexion` | `dict[str, FlexionCaseForm] \| None` | Склонение по падежам (без артикля) |

```json
{
  "Nominativ": { "form": "ich",    "html": "<span>ich</span>" },
  "Genitiv":   { "form": "meiner", "html": "<span>meiner</span>" },
  "Dativ":     { "form": "mir",    "html": "<span>mir</span>" },
  "Akkusativ": { "form": "mich",   "html": "<span>mich</span>" }
}
```

---

## Поля общие для всех частей речи

Эти поля всегда присутствуют в `dynamic` (из `WordDynamicBase`):

| Поле | Тип | Описание |
|---|---|---|
| `ipa` | `str \| None` | Транскрипция IPA |
| `audio_url` | `str \| None` | Прямая ссылка на аудиофайл Wikimedia Commons |
| `examples` | `list[Example]` | Примеры предложений |
| `translations` | `dict[str, list[Translation]]` | Переводы по языкам |
| `url` | `str \| None` | URL страницы Wiktionary |

Ссылки в `translations`:
- Если страница на de.wiktionary.org существует → прямая ссылка `https://de.wiktionary.org/wiki/word#word_(Language)`
- Иначе → `https://XX.wiktionary.org/wiki/Special:Search/word`

---

## Добавление нового языка

1. Создать `languages/XX.py` с функцией `parse(html, lemma, language, translation_langs, homonym_index, url) -> tuple[WordStatic, XxWordDynamic]`
2. Создать `schemas/XX.py` с классом `XxWordDynamic(WordDynamicBase)`
3. Зарегистрировать в `languages/__init__.py`: `"xx": "modules.wiktionary.languages.xx"`
