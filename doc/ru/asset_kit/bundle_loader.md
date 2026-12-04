# Руководство по загрузчику бандлов (`BundleLoader`)

`BundleLoader` — расширяемый парсер-оркестратор манифестов ассетов (`.json`, `.yaml` или отступной формат `TextDic` / `IndentedParser`). Он читает конфигурацию, создаёт контекст сборки (`BundleContext`) и поочерёдно передаёт секции манифеста зарегистрированным обработчикам (`BundleSectionHandler`) в порядке их приоритета, возвращая нормализованный словарь `{kind: {alias: asset_value}}`. Единственным писателем в `AssetCache` выступает `AssetManager`.

---

## 1. Архитектура и расширяемость (Section Handlers)

Вместо монолитного разбора логика разделена на независимые stateless-хендлеры (`BundleSectionHandler`), которые возвращают словари готовых объектов и обмениваются состоянием через read-only контекст `BundleContext`:

| Обработчик | Приоритет (`priority`) | Целевой `kind` | Секции манифеста | Зона ответственности |
| :--- | :--- | :--- | :--- | :--- |
| **`TextureSectionHandler`** | `10` | `textures` | `texture`, `atlas`, `textures` | Загрузка базовых текстур, нарезка спрайт-листов на регионы, регистрация имён текстур в `ctx.tex_names` / `ctx.sliced_tex_names`. |
| **`ShaderSectionHandler`** | `15` | `shaders` | `shader`, `shaders` | Загрузка GLSL-шейдеров (`.shader` или пара `.vert`/`.frag`) и дефолтных `uniform`-параметров в `ShaderAsset`. |
| **`ModelSectionHandler`** | `40` | `models` | `model`, `models` | Загрузка 3D-моделей (`.glb` / `.obj`), привязка скинов (`skin`), шейдеров (`shader`) и 3D-анимаций (`animations3d`). |
| **`AnimationSectionHandler`** | `50` | `animations` | `animations` | Компиляция 2D-анимационных клипов с разрешением кадров через `ctx.resolve_texture` (из текущего бандла или кэша). |
| **`TilesetSectionHandler`** | `60` | `tilesets` | `tileset`, `tilesets` | Разбор правил и ассетов тайлов; при обнаружении встроенных кадров (`frames`) каскадно компилирует анимационные клипы. |
| **`MapSectionHandler`** | `70` | `tilemaps` | `map`, `maps`, `tilemap`, `tilemaps` | Разбор конфигураций тайловых карт, слоёв и стартового спавна. |
| **`WorldSectionHandler`** | `80` | `worlds` | `world`, `worlds` | Разбор декларативных миров (`.world`: `tile`, `2d`, `3d`) с автоматической подгрузкой тайлсетов, моделей, текстур и анимаций. |
| **Пользовательские хендлеры** | `100` (по умолчанию) | Задаётся в `kind` | Любые (напр. `audio`, `quests`) | Подключаются через `bundle_loader.register_handler(handler)` для поддержки новых форматов и доменных объектов. |

> **Порядок выполнения и композиция (каскадная обработка):**
> * **Детерминированный порядок:** благодаря сортировке по `priority` поставщики базовых ресурсов (текстуры с `priority = 10` и шейдеры с `priority = 15`) всегда обрабатываются раньше потребителей (моделей, анимаций, тайлсетов, карт и миров), независимо от порядка секций в исходном файле.
> * **Композиция и побочные ресурсы:** хендлер может вызывать загрузку зависимых ресурсов и возвращать их в специальных побочных бакетах (`__textures__`, `__shaders__`, `__animations__`, `__animations3d__`, `__tilesets__`, `__models__`), которые `AssetManager` автоматически раскладывает по соответствующим разделам `AssetCache`.

### Единственное и множественное число секций в манифестах
Во всех декларативных файлах `asset_kit` (`.world`, `.model`, `.shader`, `.tileset`, `.tilemap` и общих бандлах) основные секции поддерживают **оба варианта записи**:
- **Единственное число** (`world:`, `model:`, `shader:`, `tileset:`, `tilemap:`) — удобно, когда в файле описывается **один** объект.
- **Множественное число** (`worlds:`, `models:`, `shaders:`, `tilesets:`, `tilemaps:`) — удобно, когда в одном файле собрано **несколько** именованных объектов (например, все уровни сложности в `minesweeper.world`).
- **Плоский синтаксис (без корневой обёртки)** — поддерживается в однообъектных файлах `.world`, `.model` и `.tileset` (`BundleLoader` сам обернёт содержимое в нужную секцию).

---

## 2. Поддерживаемые форматы манифеста

Один файл манифеста может содержать одновременно обычные текстуры, шейдеры, модели, нарезанные атласы, анимации, тайлсеты и миры.

### А. Нарезка по именованным регионам (`regions` как словарь)

```text
texture:
    name: duck_sheet
    source: duck_sheet.png
    origin: top_left          # 'top_left' (по умолчанию) | 'bottom_left'
    frame_size: 53, 43        # общий размер кадра: int, [w, h] или секция w/h
    regions:
        duck_idle:
            x: 0
            y: 0
        duck_fly1:
            x: 53
            y: 0
        duck_fly2:
            x: 106
            y: 0
            w: 60             # можно переопределить размер конкретного кадра
            h: 45

animations:
    duck_fly:
        frames: duck_fly1, duck_fly2
        fps: 8
        loop_count: 0         # 0 = бесконечно, 1 = один раз, N = N раз
        on_complete: last     # 'last' | 'first' | 'hide'
```

### Б. Автоматическая нарезка по сетке (Grid)

Если `regions` и `frames` не указаны, но задан `frame_size`, лист автоматически нарежется слева направо, сверху вниз с индексами `0, 1, 2, ...`:

```text
atlas:
    name: explosion_grid
    source: vfx/explosion.png
    frame_size: [64, 64]

animations:
    explode:
        frames: 0, 1, 2, 3, 4, 5
        fps: 15
        loop: false
        on_complete: hide
```

### В. Несколько текстур в одном манифесте (`textures`)

```text
textures:
    grass_tile: terrain/grass.png
    boss_icon:
        source: enemies/icon.png
        origin: top_left
        frame_size: 32
        regions:
            normal:
                x: 0
                y: 0
            angry:
                x: 32
                y: 0
```

---

## 3. Использование через `AssetManager`

```python
from pathlib import Path
from asset_kit.asset_cache import CacheScope

# 1. Загрузка по логическому имени (ищет в textures -> shaders -> animations -> images -> styles -> tilesets -> tilemaps -> models -> worlds)
assets.load_bundle('duck_sheet', scope=CacheScope.LOCAL)

# 2. Загрузка общих UI-атласов на всё время работы приложения
assets.load_bundle('ui_icons', scope=CacheScope.SHARED)

# 3. Загрузка по прямому пути (в обход AssetPathResolver)
assets.load_bundle(Path('D:/mods/custom_pack/bundle.json'))

# 4. Регистрация кастомного хендлера (например, в bootstrap_assets)
# assets.bundles.register_handler(QuestSectionHandler())

# 5. Получение ресурсов из загруженного бандла (или одиночных файлов)
tex_full = assets.resolve_texture('duck_sheet')             # вся текстура листа
tex_frame = assets.resolve_texture('duck_fly1')             # регион по короткому имени
tex_exact = assets.resolve_texture('duck_sheet:duck_fly1')  # регион по полному имени
shader = assets.load_shader('lit3d')                        # скомпилированный ShaderAsset
clip = assets.get_animation('duck_fly')                     # 2D-анимационный клип
tileset = assets.load_tileset('rts_nature')                 # распакованный словарь тайлсета
map_spec = assets.load_map_spec('archipelago_01')           # распакованный словарь карты
model = assets.load_model_bundle('mych')                    # 3D-модель со скином, шейдером и animations3d
world_spec = assets.load_world_bundle('dungeon_01')         # нормализованная спецификация мира
```

---

## 4. Правила разрешения имён и защита от коллизий

1. **Двойная регистрация регионов:** каждый нарезанный регион регистрируется под полным именем (`'duck_sheet:duck_fly1'`) и коротким алиасом (`'duck_fly1'`).
2. **Блокировка неоднозначных коротких алиасов:** если загрузить два атласа (`forest_sheet` и `desert_sheet`), в обоих из которых есть регион `'idle'`:
   * Короткий алиас `'idle'` **автоматически удаляется и блокируется** в `AssetCache`, чтобы игра случайно не взяла спрайт не из того атласа.
   * Обращаться к таким кадрам нужно явно: `'forest_sheet:idle'` и `'desert_sheet:idle'`.
3. **Разрешение кадров внутри анимации:**
   * При компиляции клипа `AnimationSectionHandler` ищет кадр через `ctx.resolve_texture(...)` — сначала среди текстур, уже распарсенных в текущем проходе манифеста, а затем в `AssetCache` (read-only).
   * Если в одном манифесте два атласа имеют одинаковый кадр `'idle'`, компилятор выбросит `ValueError` с требованием указать `'sheet_name:idle'`.
   * Если регион найден, кадр компилируется со ссылкой на готовую `Texture` (`{'texture': Texture, 'duration': ...}`); если нет — остаётся строковая ссылка `{'source': ..., 'duration': ...}` для отложенной загрузки.
4. **Сброс промахов (Miss Invalidation):** если кадр `'duck_fly1'` запрашивали *до* вызова `load_bundle('duck_sheet')`, запись о его отсутствии в `AssetCache` автоматически удалится при загрузке бандла.

---

## 5. Жизненный цикл и перезагрузка

* **Повторный вызов `load_bundle('duck_sheet')`:** файл манифеста не читается заново с диска (история загруженных манифестов кэшируется внутри `BundleLoader`), а `AssetManager` обновляет или возвращает записи из `AssetCache`. Чтобы перечитать файл с диска заново, передайте `force=True`.
* **Выгрузка уровня (`assets.unload_level()`):** очищает историю манифестов в `BundleLoader` и удаляет все `LOCAL`-записи (базовые текстуры, регионы, клипы, тайлсеты, карты, модели и миры уровня) из `AssetCache`, оставляя `SHARED`-бандлы нетронутыми.
