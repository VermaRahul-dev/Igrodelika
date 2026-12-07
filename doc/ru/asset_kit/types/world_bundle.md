# Декларативные бандлы миров (`.world`) в `asset_kit`

## 1. Назначение и архитектура
Файлы с расширением **`.world`** позволяют описывать уровни, арены и сцены в декларативном отступном формате (`IndentedParser`) без жёсткой привязки к коду игры.

Обработка разделена на три слоя:
1. **`WorldSectionHandler` (`asset_kit/bundles/handlers/world_handler.py`)** — парсит секции `world:` / `worlds:` (или плоский `.world`-файл без корневой обёртки), разворачивает рекурсивный `shared` и каталог `object_types` + `spawn`, определяет тип мира (`tile`, `2d`, `3d`) и подтягивает вложенные или внешние ресурсы (тайлсеты, текстуры, покадровые анимации, `.model`-бандлы).
2. **`BundleLoader` (`asset_kit/bundles/loader.py`)** — находит `<name>.world` в директориях поиска `worlds` (`assets/worlds/`) и прогоняет его через зарегистрированные хендлеры в порядке приоритета.
3. **`AssetManager` (`asset_kit/manager/`, `BundleAssetMixin`)** — сохраняет нормализованный словарь мира в `AssetCache` (`kind='worlds'`) и раскладывает побочные ресурсы (`__tilesets__`, `__animations__`, `__models__`, `__textures__`, `__shaders__`, `__animations3d__`) по соответствующим разделам кэша.

### Особенности синтаксиса `IndentedParser`
- Каждая строка должна содержать разделитель `:` (`ключ: значение` или `секция:`).
- Списки оформляются только в квадратных скобках `[ ... ]` (в одну строку или многострочно). YAML-синтаксис со списками через `- элемент` **не поддерживается**.
- Встроенные словари оформляются в фигурных скобках `{ key: val, ... }`.

---

## 2. Загрузка в коде игры

```python
from asset_kit import AssetManager

assets = AssetManager.default()

# Загрузить конкретный мир по имени файла assets/worlds/level_01.world (id мира = 'level_01')
world_spec = assets.load_world_bundle('level_01')

# Или загрузить общий бандл, внутри которого есть секция world: / worlds:
bundle = assets.load_bundle('campaign_act1')
world_spec = bundle['worlds']['level_01']
```

При загрузке `assets.load_world_bundle('level_01')` все упомянутые внутри тайлсеты, текстуры, 2D- и 3D-анимации и модели автоматически попадают в кэш `AssetManager` и доступны по своим именам.

---

## 3. Типы миров (`type`)

`WorldSectionHandler` поддерживает три типа миров. Поле `type` можно указать явно или опустить — хендлер определит его автоматически по ключам:
- **`type: tile`** — если есть ключи `rows`, `cols`, `layers`, `tileset`, `tilesets` или `maps`.
- **`type: 3d`** — если есть ключи `models`, `camera`, `colliders` или `lighting`.
- **`type: 2d`** — во всех остальных случаях (аркады, шутеры, физические арены).

---

## 4. Примеры манифестов `.world`

### Вариант А. Тайловый мир — всё в одном файле (`assets/worlds/dungeon_01.world`)
Удобен для автономных уровней: текстуры, тайлсет, слои сетки и стартовые сущности лежат в одном файле (идентификатор `'dungeon_01'` берётся из имени файла).

```text
world:
  rows: 6
  cols: 8
  fog_enabled: true
  default_move_cost: 1.0

  tilesets:
    dungeon:
      layers:
        terrain:
          0: { asset: floor.png }
          1: { asset: road.png, cost: 0.5 }
          2: { asset: water.png, blocks_move: true, blocks_vision: false }
        walls:
          1: { asset: wall.png, blocks_move: true, blocks_vision: true }

  layers:
    shared:
      default: 0
    terrain:
      z_index: 0
      tileset: dungeon
      grid: [
        [ 0, 0, 0, 0, 0, 1, 0, 0 ],
        [ 0, 0, 0, 0, 0, 1, 0, 0 ],
        [ 0, 0, 2, 2, 0, 1, 0, 0 ],
        [ 0, 0, 2, 2, 0, 1, 0, 0 ],
        [ 0, 0, 0, 0, 0, 1, 0, 0 ],
        [ 0, 0, 0, 0, 0, 1, 0, 0 ]
      ]
    walls:
      z_index: 1
      blocks_move: true
      blocks_vision: true
      tileset: dungeon
      grid: [
        [ 1, 1, 1, 1, 1, 0, 1, 1 ],
        [ 1, 0, 0, 0, 0, 0, 0, 1 ],
        [ 1, 0, 0, 0, 0, 0, 0, 1 ],
        [ 1, 0, 0, 0, 0, 0, 0, 1 ],
        [ 1, 0, 0, 0, 0, 0, 0, 1 ],
        [ 1, 1, 1, 1, 1, 0, 1, 1 ]
      ]

  objects: [
    { id: hero, kind: warrior, team: player, row: 1, col: 2 },
    { id: orc_1, kind: orc, team: enemy, row: 4, col: 6 }
  ]
```

---

### Вариант Б. Несколько уровней в одном файле с `shared` (`assets/worlds/minesweeper.world`)
Удобен, когда в одном бандле хранятся несколько уровней сложности (`worlds:`), а общие настройки, слои и темы оформления вынесены в корневой блок `shared:`:

```text
shared:
  fog_enabled: false
  tilesets: [ms_light, ms_dark]
  default_tileset: ms_light
  background_shader: radar_grid
  layers:
    shared:
      default: 0
    board: { z_index: 0 }
    icons: { z_index: 1 }

worlds:
  small:
    label: size.small
    rows: 9
    cols: 9
    mines: 10

  medium:
    label: size.medium
    rows: 14
    cols: 14
    mines: 32
```

---

### Вариант В. Мульти-картовый мир (`maps:`) с шаблонами `object_types` и `spawn`
Используется, когда в одном мире сосуществуют несколько карт (например, поверхность `surface` и подземелье `dungeon`, или разные представления одной локации). Общие параметры выносятся в `shared:`, шаблоны сущностей — в `object_types:`, а стартовая расстановка — в `spawn:`:

```text
shared:
  rows: 20
  cols: 20
  tilesets: [heroes_terrain]
  object_types:
    hero:
      kind: hero
      team: player
      vision_radius: 5
      assets: { default: knight_idle }
    skeleton:
      kind: monster
      team: enemy
      blocks_cell: true
      assets: { default: skeleton_idle }
  layers:
    shared:
      default: 0
    ground: { z_index: 0 }

# Общие сущности мира (видны и активны на всех картах)
spawn: [
  { id: main_hero, type: hero, row: 4, col: 4 }
]

active_map: surface
maps:
  surface:
    layers:
      ground: { grid: [ ... ] }
  dungeon:
    layers:
      ground: { grid: [ ... ] }
    # Локальные сущности (активны только при переключении на карту 'dungeon')
    spawn: [
      { id: boss_skel, type: skeleton, row: 10, col: 12, scale: 1.3 }
    ]
```

---

### Вариант Г. 2D-аркада / шутер (`assets/worlds/space_arena.world`)
Используется для нетайловых 2D-игр со свободными координатами `(x, y)` и размерами арены.

```text
textures:
  bg_space: { source: space_bg.png, wrap: repeat }
  ship_player: player_ship.png
  asteroid_big: asteroid.png

world:
  type: 2d
  bounds: [1920, 1080]
  background: bg_space
  background_shader: starfield

  objects: [
    { id: player, kind: ship, team: player, texture: ship_player, x: 960, y: 200 },
    { id: rock_1, kind: obstacle, team: neutral, texture: asteroid_big, x: 450, y: 700 }
  ]
```

---

### Вариант Д. 3D-сцена (`assets/worlds/two_rooms.world`)
Позволяет декларативно описать 3D-уровень с камерой, внешними `.model`-бандлами и стартовой расстановкой объектов.

```text
world:
  type: 3d

  camera:
    pos: [0.0, 1.6, 4.0]
    yaw: 0.0
    pitch: 0.0
    fov: 60.0

  models: [mych]          # подгрузит assets/models/mych.model со скином, шейдером и animations3d

  objects: [
    { id: chair_1, kind: prop, model: chairDesk, pos: [-1.2, 0.0, -3.0], height: 1.2 },
    { id: npc_mych, kind: character, model: mych, pos: [0.8, 0.0, -3.0], height: 1.7, default_animation: idle }
  ]
```

---

## 5. Правила и рекомендации
- **Единый источник правды для имён:** при одиночной секции (`world:`) или плоском файле идентификатором мира всегда становится имя файла без расширения (`stem`). Во множественных секциях (`worlds:`) идентификатором каждого мира становится ключ его подсекции (кроме зарезервированного ключа `shared`). Дублировать поле `id:` внутри файла не нужно.
- **Плоский синтаксис:** если в `.world`-файле описывается один тайловый мир, корневую секцию `world:` можно опустить — `WorldSectionHandler.normalize_root()` автоматически обернёт ключи `rows`, `cols`, `layers` в `{'world': raw}`.
- **Порядок секций в одном файле:** при обработке бандла хендлеры запускаются по приоритету (`textures` → `shaders` → `models` → `animations` → `tilesets` → `tilemaps` → `worlds`), поэтому в `WorldSectionHandler` уже доступны текстуры, шейдеры и модели, объявленные выше в том же файле.
- **Чистота границ:** `WorldSectionHandler` возвращает только нормализованный словарь конфигурации и ссылки на ассеты `asset_kit`. Создание игровых объектов (`TileMap`, `TileWorld`, `World3D`) выполняется на стороне `game_engine`.
