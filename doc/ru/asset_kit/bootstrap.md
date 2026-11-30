# Руководство по инициализации и сборке приложения (`bootstrap.py`)

`bootstrap.py` — единая точка сборки (Composition Root) проекта. Модуль связывает платформенно-независимое ядро `asset_kit` с драйверами конкретного движка (Kivy, Headless/тесты или другой рендерер), настраивает приоритет папок запускаемого приложения и подключает кодеки для тем, стилей и меню.

---

## 1. Главные принципы работы

1. **Ленивая инициализация (Zero side-effects on import):** простой импорт `from bootstrap import get_assets` или `from ui import Theme` ничего не запускает и не создаёт окно Kivy. Инициализация происходит только при первом обращении к `get_assets()` или явном вызове `bootstrap_assets()`.
2. **Идемпотентность:** повторные вызовы `bootstrap_assets()` или `get_assets()` мгновенно возвращают уже созданный `AssetManager.shared`, не перезагружая стили и ресурсы заново.
3. **Автоопределение директории запуска:** при запуске любой демки, игры или утилиты из VS Code (`sys.argv[0]`) система автоматически находит папку запускаемого скрипта и ставит её на **первое место** по приоритету поиска ассетов.

---

## 2. Приоритет поиска ресурсов при старте

`bootstrap_assets()` выстраивает каскад директорий строго от частного к общему:

1. **Папка запускаемого приложения (`app_dir` / `sys.argv[0]`):** `demos/my_demo/assets/<kind>/` (высший приоритет — локальные ассеты демки/игры перекрывают общие).
2. **Корень проекта (`project_root`):** `project/assets/<kind>/` и `project/resources/<kind>/`.
3. **Встроенные ресурсы UI (`ui/`):** `project/ui/<kind>/` (базовые темы, системные стили, дефолтные шрифты — самый низкий приоритет).

---

## 3. Сценарии использования

### А. Запуск любой демки или приложения в VS Code (по умолчанию)

В точках входа UI (например, при создании базового `App` или экрана) достаточно вызвать `get_assets()`:

```python
from bootstrap import get_assets

# При первом вызове автоматически:
# 1. Определит папку демки
# 2. Подключит Kivy-драйверы и снимет ScreenMetrics
# 3. Зарегистрирует Theme, Style, MenuParser и загрузит стили
# 4. Создаст и применит тему по умолчанию
assets = get_assets()
```

### Б. Игра с индивидуальными настройками (язык, своя папка)

Если игре нужен фиксированный язык или отключено автоопределение локали, вызовите `bootstrap_assets()` в самом начале `main.py` до запуска UI:

```python
from bootstrap import bootstrap_assets
from asset_kit.asset_cache import CacheScope

assets = bootstrap_assets(
    lang='ru',
    auto_detect_lang=False,
)

# Загружаем бандлы игры
assets.load_bundle('ui_atlas', scope=CacheScope.SHARED)
assets.load_bundle('level_01', scope=CacheScope.LOCAL)
```

### В. CLI-инструменты и генераторы контента (без окна и UI)

Для скриптов, которые генерируют текстуры (например, 3D-текст или атласы) и сохраняют их на диск, можно отключить применение UI-темы:

```python
from pathlib import Path
from bootstrap import bootstrap_assets

assets = bootstrap_assets(backend='kivy', apply_ui_theme=False)
assets.save_texture(generated_tex, Path('D:/exports/title_3d.png'))
```

### Г. Юнит-тесты (`pytest`) и CI без графического окружения

Для тестирования логики загрузки, кэша, бандлов и локализации используется режим `backend='headless'`:

```python
from bootstrap import bootstrap_assets

assets = bootstrap_assets(
    backend='headless',
    lang='en',
    auto_detect_lang=False,
    apply_ui_theme=False,
)
```

---

## 4. Важные нюансы

1. **Порядок вызова при кастомной настройке:** чтобы сработала кастомная конфигурация (например, `lang='en'` или `backend='headless'`), `bootstrap_assets(...)` должен быть вызван **раньше**, чем любой другой код успеет дёрнуть `get_assets()`.
2. **Сброс состояния между тестами:** поскольку `AssetManager.shared` сохраняется на уровне процесса, в фикстурах `pytest` перед запуском нового теста сбрасывайте синглтоны:
   ```python
   AssetManager.shared = None
   AssetPathResolver.shared = None
   LocalizationStore.shared = None
   ```
3. **Подключение нового графического движка:** чтобы перевести проект на другой рендерер (например, Arcade или Raylib), достаточно добавить новую ветку `elif backend == 'arcade':` в `bootstrap_assets()` и передать соответствующие реализации `TextureBackend`, `SoundBackend`, `GlyphBackend` и `FontBackend`. Остальной код игры и UI менять не потребуется.
