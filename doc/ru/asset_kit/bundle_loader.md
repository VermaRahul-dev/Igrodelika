# Руководство по загрузчику бандлов (`BundleLoader`)

`BundleLoader` — расширяемый оркестратор загрузки манифестов ассетов (`.json` или отступной формат `TextDic`). Он читает конфигурацию, создаёт общий контекст сборки (`BundleContext`) и поочерёдно передаёт секции манифеста зарегистрированным обработчикам (`BundleSectionHandler`) в порядке их приоритета.

---

## 1. Архитектура и расширяемость (Section Handlers)

Вместо монолитного разбора логика разделена на независимые хендлеры, обменивающиеся данными через `BundleContext`:

| Обработчик | Приоритет (`priority`) | Секции манифеста | Зона ответственности |
| :--- | :--- | :--- | :--- |
| **`TextureSectionHandler`** | `10` | `texture`, `atlas`, `textures` | Загрузка базовых текстур, нарезка спрайт-листов на регионы, запись имён текстур в `ctx.tex_names` / `ctx.sliced_tex_names`. |
| **`AnimationSectionHandler`** | `50` | `animations` | Компиляция анимационных клипов с разрешением кадров из кэша и текстур текущего контекста (`ctx.tex_names`). |
| **Пользовательские хендлеры** | `100` (по умолчанию) | Любые (например, `tilemap`, `audio`) | Подключаются через `bundle_loader.register_handler(handler)` (например, в `bootstrap_assets`) для поддержки тайловых карт, уровней и других форматов. |

> **Порядок выполнения:** благодаря сортировке по `priority` поставщики ресурсов (текстуры и атласы с `priority = 10`) всегда обрабатываются раньше потребителей (анимаций и тайловых карт с `priority = 50`), независимо от того, в каком порядке секции записаны в файле.

---

## 2. Поддерживаемые форматы манифеста

Один файл манифеста может содержать одновременно обычные текстуры, нарезанные атласы и анимации.

### А. Нарезка по именованным регионам (`regions` как словарь)

```yaml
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

```yaml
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

```yaml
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

# 1. Загрузка по логическому имени (ищет в textures -> animations -> images -> styles)
assets.load_bundle('duck_sheet', scope=CacheScope.LOCAL)

# 2. Загрузка общих UI-атласов на всё время работы приложения
assets.load_bundle('ui_icons', scope=CacheScope.SHARED)

# 3. Загрузка по прямому пути (в обход AssetPathResolver)
assets.load_bundle(Path('D:/mods/custom_pack/bundle.json'))

# 4. Регистрация кастомного хендлера (например, в bootstrap_assets)
# assets.bundles.register_handler(TilemapSectionHandler())

# 5. Получение ресурсов из загруженного бандла
tex_full = assets.resolve_texture('duck_sheet')             # вся текстура листа
tex_frame = assets.resolve_texture('duck_fly1')             # регион по короткому имени
tex_exact = assets.resolve_texture('duck_sheet:duck_fly1')  # регион по полному имени
clip = assets.get_animation('duck_fly')                     # скомпилированный клип
```

---

## 4. Правила разрешения имён и защита от коллизий

1. **Двойная регистрация регионов:** каждый нарезанный регион регистрируется под полным именем (`'duck_sheet:duck_fly1'`) и коротким алиасом (`'duck_fly1'`).
2. **Блокировка неоднозначных коротких алиасов:** если загрузить два атласа (`forest_sheet` и `desert_sheet`), в обоих из которых есть регион `'idle'`:
   * Короткий алиас `'idle'` **автоматически удаляется и блокируется** в `AssetCache`, чтобы игра случайно не взяла спрайт не из того атласа.
   * Обращаться к таким кадрам нужно явно: `'forest_sheet:idle'` и `'desert_sheet:idle'`.
3. **Разрешение кадров внутри анимации:**
   * При компиляции клипа `AnimationSectionHandler` сначала ищет кадр среди текстур текущего манифеста (`ctx.tex_names`).
   * Если в одном манифесте два атласа имеют одинаковый кадр `'idle'`, компилятор выбросит `ValueError` с требованием указать `'sheet_name:idle'`.
   * Если регион найден в кэше, кадр компилируется со ссылкой на готовую `Texture` (`{'texture': Texture, 'duration': ...}`); если нет — остаётся строковая ссылка `{'source': ..., 'duration': ...}` для отложенной загрузки.
4. **Сброс промахов (Miss Invalidation):** если кадр `'duck_fly1'` запрашивали *до* вызова `load_bundle('duck_sheet')`, запись о его отсутствии в `AssetCache` автоматически удалится при загрузке бандла.

---

## 5. Жизненный цикл и перезагрузка

* **Повторный вызов `load_bundle('duck_sheet')`:** манифест не парсится повторно с диска (история загруженных манифестов кэшируется внутри `BundleLoader`). Чтобы перечитать файл заново, передайте `force=True`.
* **Выгрузка уровня (`assets.unload_level()`):** очищает историю манифестов в `BundleLoader` и удаляет все `LOCAL`-записи (базовые текстуры, регионы и клипы уровня) из `AssetCache`, оставляя `SHARED`-бандлы нетронутыми.
