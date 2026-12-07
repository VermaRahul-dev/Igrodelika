# Руководство по добавлению новых манифестов в `asset_kit`

Архитектура `asset_kit` позволяет добавлять новые типы манифестов (диалоги, квесты, таблицы лута, пользовательские форматы уровней и т. д.) без изменения ядра `AssetIO` и парсера `TextDicLoader`. Любой новый формат автоматически получает поддержку `.json`, отступного `TextDic`, локализации (`lang`), пользовательских модов и кэширования по `CacheScope`.

---

## Выбор сценария интеграции

Перед добавлением определите, к какому типу относится новый манифест:

| Сценарий | Описание | Примеры | Что требуется реализовать |
| :--- | :--- | :--- | :--- |
| **А. Простой объект (Codec)** | Самостоятельная структура данных без подгрузки текстур, шейдеров или звуков. | `LootTable`, `DialogTree`, `Theme`, `Style` | Шаги **1 → 2 → 3** (`AssetIO.register_codec`) |
| **Б. Составной бандл (Handler)** | Ссылается на другие ассеты (текстуры, анимации, звуки) и должен компилироваться/выгружаться вместе с уровнем. | `QuestBundle`, `Cutscene`, `World`, `Tileset` | Шаги **1 → 4** (`BundleSectionHandler` + `BundleLoader`) |

---

## Шаг 1. Регистрация категории (`kind`) в `AssetPathResolver` и `BundleLoader`

1. Добавьте новую категорию и список поддерживаемых расширений (в порядке приоритета) в `EXTS_BY_KIND` внутри `asset_kit/path_resolver.py`:

```python
EXTS_BY_KIND: dict[str, tuple[str, ...]] = {
    ...,
    'dialogs': ('.dialog', '.json', '.txt'),
    'quests': ('.quest', '.json', '.txt'),
}
```

2. Если манифест будет загружаться через `assets.load_bundle('quest_01')` без указания расширения, добавьте дефолтный суффикс в `DEFAULT_SUFFIX_BY_KIND` внутри `asset_kit/bundles/loader.py`:

```python
DEFAULT_SUFFIX_BY_KIND: dict[str, str] = {
    ...,
    'quests': '.quest',
}
```

* Если манифест зависит от разрешения или плотности пикселей экрана, добавьте его также в `SCREEN_QUALIFIED_KINDS`.
* После этого резолвер начнёт автоматически искать файлы в `assets/<kind>/` (включая подпапки локализации вроде `assets/quests/ru/`) и в пользовательских директориях рядом с `.exe`.

---

## Сценарий А: Простой объект через `AssetIO.register_codec`

### Шаг 2. Создание доменной модели (`from_dict` / `to_dict`)

Создайте dataclass-модель в `asset_kit/models/`, реализующую сериализацию из обычного `dict` и обратно:

```python
from dataclasses import dataclass, field
from typing import Any


@dataclass
class DialogLine:
    speaker: str
    text: str


@dataclass
class DialogTree:
    id: str
    lines: list[DialogLine] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> 'DialogTree':
        lines = [
            DialogLine(speaker=str(item['speaker']), text=str(item['text']))
            for item in data.get('lines', [])
        ]
        return cls(id=str(data.get('id', 'default')), lines=lines)

    def to_dict(self) -> dict[str, Any]:
        return {
            'id': self.id,
            'lines': [vars(line) for line in self.lines],
        }
```

### Шаг 3. Регистрация кодека в `bootstrap.py`

В точке сборки приложения (`bootstrap_assets`) свяжите `kind` с методами модели через `register_codec`:

```python
io.register_codec('dialogs', DialogTree.from_dict, DialogTree.to_dict)
```

После регистрации `AssetIO` прозрачно читает и сохраняет манифест как в `.json`, так и в отступном `TextDic` (например, `assets/dialogs/intro.dialog`):

```python
# Загрузка по логическому имени (с учётом языка и пользовательских модов)
dialog, resolved_path = assets.io.load_object('intro', kind='dialogs')

# Сохранение в пользовательскую директорию рядом с .exe
assets.io.save_object(dialog, 'custom_intro', kind='dialogs', fmt='dialog')
```

---

## Сценарий Б: Составной манифест через `BundleSectionHandler`

### Шаг 4. Создание и регистрация хендлера секции

Для манифестов, которые подтягивают текстуры, анимации или раскладываются в `AssetCache` по `CacheScope` (и автоматически очищаются в `assets.unload_level()`), создайте обработчик, реализующий протокол `BundleSectionHandler`:

```python
from typing import Any
from asset_kit.bundles.context import BundleContext


class QuestSectionHandler:
    """Обработчик секций `quest` и `quests` в манифестах бандлов."""

    kind: str = 'quests'
    priority: int = 90  # выполняется после текстур (10), шейдеров (15) и анимаций (50)

    def can_handle(self, section_key: str) -> bool:
        return section_key in ('quest', 'quests')

    def normalize_root(self, raw: dict[str, Any]) -> dict[str, Any]:
        """Позволяет писать плоские .quest-файлы без корневой обёртки `quest:`."""
        if 'quest' in raw or 'quests' in raw:
            return raw
        if 'objectives' in raw or 'reward' in raw:
            return {'quest': dict(raw)}
        return raw

    def handle(self, section_key: str, value: Any, ctx: BundleContext) -> dict[str, Any]:
        if not isinstance(value, dict):
            return {}

        items = {ctx.default_name: value} if section_key == 'quest' else value
        out: dict[str, Any] = {}

        for quest_id, cfg in items.items():
            if not isinstance(cfg, dict):
                continue
            qid = str(quest_id).strip()
            spec = dict(cfg)
            spec['id'] = qid

            # При необходимости можно разрешить иконку квеста из бандла или кэша
            icon_name = spec.get('icon')
            if isinstance(icon_name, str) and ctx.resolve_texture is not None:
                spec['icon_texture'] = ctx.resolve_texture(icon_name)

            out[qid] = spec

        return out
```

Зарегистрируйте хендлер в `bootstrap_assets()` (или в `BundleLoader._register_default_handlers()`):

```python
assets.bundles.register_handler(QuestSectionHandler())
```

После этого квесты автоматически работают через стандартный конвейер бандлов:

```python
# Загрузит assets/quests/chapter_1.quest и закэширует в AssetCache['quests'] с scope=LOCAL
assets.load_bundle('chapter_1', scope=CacheScope.LOCAL)

# Получение распарсенного квеста из кэша
entry = assets.cache.get('quests', 'chapter_1')
quest_data = entry.value if entry is not None else None

# При выгрузке уровня запись из 'quests' удалится автоматически
assets.unload_level()
```

---

## Важные нюансы

1. **Единые правила `TextDicLoader`:** для всех не-`.json` расширений (`.quest`, `.dialog`, `.world`, `.tileset`, `.menu`) автоматически работают отступная вложенность, списки через запятую и кортежи метрик (`16dp`, `50%`).
2. **Единый источник правды для имён:** в одиночных файлах (`chapter_1.quest`) ключом объекта становится `ctx.default_name` (имя файла без расширения), а во множественных секциях (`quests:`) — ключ подсекции. Дублировать поле `id` внутри файла не нужно.
3. **Пользовательские уровни и моды:** любой манифест, зарегистрированный по этой схеме, автоматически подхватывается из папки `assets/<kind>/` рядом с `.exe` в собранном билде.
