# Декларативные бандлы миров (`.world`) в `asset_kit`

## 1. Назначение и архитектура
Файлы с расширением **`.world`** позволяют описывать уровни, арены и сцены в декларативном отступном формате (`IndentedParser`) без жёсткой привязки к коду игры.

Обработка разделена на три слоя:
1. **`WorldSectionHandler` (`asset_kit/handlers/world_handler.py`)** — парсит секции `world:` / `worlds:` (или плоский `.world`-файл без корневой обёртки), определяет тип мира (`tile`, `2d`, `3d`) и подтягивает вложенные или внешние ресурсы (тайлсеты, текстуры, покадровые анимации, `.model`-бандлы).
2. **`BundleLoader` (`asset_kit/bundle_loader.py`)** — находит `<name>.world` в директориях поиска `worlds` (`assets/worlds/`) и прогоняет его через зарегистрированные хендлеры в порядке приоритета.
3. **`AssetManager` (`asset_kit/asset_manager.py`)** — сохраняет нормализованный словарь мира в `AssetCache` (`kind='worlds'`) и раскладывает побочные ресурсы (`__tilesets__`, `__animations__`, `__models__`, `__textures__`, `__shaders__`, `__animations3d__`) по соответствующим разделам кэша.

### Особенности синтаксиса `IndentedParser`
- Каждая строка должна содержать разделитель `:` (`ключ: значение` или `секция:`).
- Списки оформляются только в квадратных скобках `[ ... ]` (в одну строку или многострочно). YAML-синтаксис со списками через `- элемент` **не поддерживается**.
- Встроенные словари оформляются в фигурных скобках `{ key: val, ... }`.

---

## 2. Загрузка в коде игры

```python
from asset_kit.asset_manager import AssetManager

assets = AssetManager.default()

# Загрузить конкретный мир по имени файла assets/worlds/level_01.world
world_spec = assets.load_world_bundle('level_01')

# Или загрузить общий бандл, внутри которого есть секция world: / worlds:
bundle = assets.load_bundle('campaign_act1')
world_spec = bundle['worlds']['level_01']
```

При загрузке `assets.load_world_bundle('level_01')` все упомянутые внутри тайлсеты, текстуры, 2D- и 3D-анимации и модели автоматически попадают в кэш `AssetManager` и доступны по своим именам.

---

## 3. Типы миров (`type`)

`WorldSectionHandler` поддерживает три типа миров. Поле `type` можно указать явно или опустить — хендлер определит его автоматически по ключам:
- **`type: tile`** — если есть ключи `rows`, `cols`, `layers`, `tileset` или `tilesets`.
- **`type: 3d`** — если есть ключи `models`, `camera`, `colliders` или `lighting`.
- **`type: 2d`** — во всех остальных случаях (аркады, шутеры, физические арены).

---

## 4. Примеры манифестов `.world`

### Вариант А. Тайловый мир — всё в одном файле (`assets/worlds/dungeon_01.world`)
Удобен для автономных уровней: текстуры, тайлсет, слои сетки и стартовые сущности лежат в одном файле.

```text
world:
  id: dungeon_01
  type: tile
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

### Вариант Б. Мультикарты со сменой тем тайлсетов (`assets/worlds/minesweeper.world`)
Удобен, когда в одном бандле хранятся несколько уровней или уровней сложности (`worlds:`), а также несколько тем оформления (`tilesets: [ms_light, ms_dark]`) для переключения в игре на лету.

```text
worlds:
  small:
    label: size.small
    rows: 9
    cols: 9
    mines: 10
    fog_enabled: false
    tilesets: [ms_light, ms_dark]
    default_tileset: ms_light
    background_shader: radar_grid
    layers:
      board: { z_index: 0, default: 0 }
      icons: { z_index: 1, default: 0 }

  medium:
    label: size.medium
    rows: 14
    cols: 14
    mines: 32
    fog_enabled: false
    tilesets: [ms_light, ms_dark]
    default_tileset: ms_light
    background_shader: radar_grid
    layers:
      board: { z_index: 0, default: 0 }
      icons: { z_index: 1, default: 0 }
```

---

### Вариант В. 2D-аркада / шутер (`assets/worlds/space_arena.world`)
Используется для нетайловых 2D-игр со свободными координатами `(x, y)` и размерами арены.

```text
textures:
  bg_space: { source: space_bg.png, wrap: repeat }
  ship_player: player_ship.png
  asteroid_big: asteroid.png

world:
  id: space_arena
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

### Вариант Г. 3D-сцена (`assets/worlds/two_rooms.world`)
Позволяет декларативно описать 3D-уровень с камерой, внешними `.model`-бандлами и стартовой расстановкой объектов.

```text
world:
  id: two_rooms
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
- **Плоский синтаксис**: если в `.world`-файле описывается один тайловый мир, корневую секцию `world:` можно опустить — `BundleLoader` автоматически обернёт ключи `rows`, `cols`, `layers`, `tileset` в `{'world': raw}`.
- **Порядок секций в одном файле**: при обработке бандла хендлеры запускаются по приоритету (`textures` → `shaders` → `animations` → `tilesets` → `tilemaps` → `models` → `worlds`), поэтому в `WorldSectionHandler` уже доступны текстуры и шейдеры, объявленные выше в том же файле.
- **Чистота границ**: `WorldSectionHandler` возвращает только нормализованный словарь конфигурации и ссылки на ассеты `asset_kit`. Создание игровых объектов (`TileMap`, `TileWorld`, `World3D`) выполняется на стороне `game_engine`.



### Единственное и множественное число секций в манифестах
Во всех декларативных файлах `asset_kit` (`.world`, `.model`, `.shader`, `.tileset`, `.tilemap` и общих бандлах) основные секции поддерживают **оба варианта записи**:
- **Единственное число** (`world:`, `model:`, `shader:`, `tileset:`, `tilemap:`) — удобно, когда в файле описывается **один** объект.
- **Множественное число** (`worlds:`, `models:`, `shaders:`, `tilesets:`, `tilemaps:`) — удобно, когда в одном файле собрано **несколько** именованных объектов (например, все уровни сложности в `minesweeper.world`).
- **Плоский синтаксис (без корневой обёртки)** — поддерживается в однообъектных файлах `.world`, `.model` и `.tileset` (парсер сам обернёт содержимое в нужную секцию).

