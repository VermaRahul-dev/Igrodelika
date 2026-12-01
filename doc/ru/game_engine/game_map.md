# Архитектура игрового движка (`game_engine`)

Движок построен по принципу **Event-Driven Command Pattern** (событийно-ориентированная архитектура с очередью команд) и полностью отвязан от UI/рендерера (Kivy).

```text
┌──────────────────────────────────────────────────────────────────────┐
│                         UI / Renderer (Kivy)                         │
│  TileMapView (рисует TileMap и EntityRegistry, ловит клики мыши)     │
└───────────────┬──────────────────────────────────────▲───────────────┘
                │ send_command(WorldCommand)           │ world.on(Event)
                ▼                                      │
┌──────────────────────────────────────────────────────────────────────┐
│                     World / TileWorld (Ядро симуляции)               │
│  1. Исполняет команды -> 2. Обновляет мир -> 3. Рассылает события    │
├───────────────┬──────────────────────┬───────────────┬───────────────┤
│   TileMap     │    EntityRegistry    │  TeamManager  │   Mixins      │
│  (Слои NumPy, │ (Сущности, спавн,    │ (Дипломатия,  │ (Navigation,  │
│   tileset,    │  пространственный    │  ресурсы, ИИ  │  Selection)   │
│   туман, пути)│  индекс клеток)      │  контроллеры) │               │
└───────────────┴──────────────────────┴───────────────┴───────────────┘
```

---

## 1. Базовый цикл мира (`game_engine/world.py`)

Класс **`World`** управляет игровым временем, очередью входящих приказов и шиной исходящих событий.

### Как проходит один тик (`world.tick(dt)`):
1. **Исполнение команд (`handle_command`)**: Мир забирает все `WorldCommand`, накопленные с прошлого кадра от игрока и ИИ, и применяет их к состоянию мира.
2. **Шаг симуляции (`update(dt)`)**: Обновляются опасные зоны, сущности, пространственный индекс и туман войны.
3. **Рассылка событий (`emit` → `on` / `teams`)**: Накопленные `WorldEvent` отправляются:
   * Внешним подписчикам (UI, звук, анимации) с поддержкой наследования классов (MRO).
   * Контроллерам команд (`TeamManager.dispatch_event`), с фильтрацией по `event.target_team`.
4. **Ход ИИ (`TeamManager.collect_commands`)**: Контроллеры команд обдумывают полученные события и возвращают новые `WorldCommand`, которые исполнятся на следующем тике.

---

## 2. Тайловый мир и жизненный цикл (`game_engine/worlds/tile/`)

Класс **`TileWorld`** наследуется от `World` и добавляет работу с двумерными сетками, несколькими картами и опциональными подсистемами.

### Модули пакета `tile/`:
* **`tile_world.py` (`TileWorld`)** — ядро тайлового мира.
* **`tile_map.py` (`TileMap`)** — хранение слоев в NumPy-массивах, туман войны (Bresenham), опасные зоны, сохранение/загрузка в `.npz`.
* **`layer_rule.py` (`LayerRule`)** — правила слоя и привязка ассетов (`tileset`), предкомпиляция плоских кэшей стоимости (`_resolved_costs`) и блокировки обзора (`_vision_block_ids`).
* **`navigation.py` (`TileNavigationMixin`)** — поиск пути (`query_path`, `find_path`) и групповое движение отрядов (`allocate_group_targets`, `move_units_to`).
* **`selection_ops.py` (`TileSelectionMixin`)** — выделение юнитов точкой и рамкой (`select_at_point`, `select_in_world_rect`, `move_selected_to`). Отключается флагом `selection_enabled=False` (например, для Сапера).

### Жизненный цикл инициализации и мультикартность:
`TileWorld` поддерживает несколько карт в одном мире (`self.maps: dict[str, TileMap]`), сохраняя свойство `world.map` для работы с активной картой.

* **`first_build_map()`** — переопределяется в наследнике для создания стартовых карт через `self.build_map(name, rows, cols, ...)`.
* **`first_spawn()`** — переопределяется в наследнике для начальной расстановки объектов (`self.spawn(...)`) и подключения ИИ.
* **`map_ready` / `spawn_ready`** — защитные флаги; `tick(dt)` не запустит симуляцию, пока оба флага не станут `True`.
* **`initialize_world(rebuild=False)`** — единая точка запуска генерации или полного перезапуска мира.

---

## 3. Слой карты и ассеты (`LayerRule` + `TileMap`)

`TileMap` сама хранит и визуальные ассеты тайлов, и их физические свойства в едином словаре `tileset`.

### Пример настройки слоя:
```python
tmap = self.build_map('overworld', rows=32, cols=32, fog_enabled=True)

tmap.add_visual_layer('ground', z_index=0, tileset={
    1: {'asset': 'tile_grass', 'cost': 1.0},
    2: {'asset': 'tile_road',  'cost': 0.6},
    3: {'asset': 'tile_water', 'blocks_move': True},
})

tmap.add_visual_layer('objects', z_index=1, tileset={
    10: {'asset': 'bush', 'cost': 1.5},
    11: {'asset': 'wall', 'blocks_move': True, 'blocks_vision': True},
})
```
* **Производительность:** При изменении тайлсета (`set_layer_tileset`) `LayerRule.rebuild_derived()` собирает плоские таблицы. Пересчет коллизий карты (`_recompute_cell_rules_rect`) запускается **только** если изменились `cost`, `blocks_move` или `blocks_vision` (смена цвета/скина происходит мгновенно).
* **Виджет (`TileMapView`)**: Автоматически считывает `tileset` из `TileMap` и кэширует скомпилированные спрайты по версии слоя (`_tileset_version`). Ручной вызов `set_layer_styles` нужен только для переопределения темы поверх базовой.

---

## 4. Команды, дипломатия и ИИ (`game_engine/teams.py`)

* **`TeamConfig`** — параметры команды (ID, имя, цвет, ресурсы).
* **`TeamManager`** — хранит матрицу отношений (`Relation.NEUTRAL`, `ALLY`, `ENEMY`) и управляет списком контроллеров каждой команды.
* **`TeamController`** — базовый класс для ИИ или автоматического ассистента игрока:
  * `on_event(event, world)` — обновляет внутреннюю память ИИ при получении событий.
  * `think(dt, world) -> list[WorldCommand]` — формирует приказы на следующий тик.
* **Совместное управление**: К одной команде можно прикрепить ИИ-помощника (например, для добычи ресурсов), в то время как игрок параллельно отправляет свои `WorldCommand` кликами из UI.

---

## 5. Сущности и пространственный индекс (`TileGameObject` + `EntityRegistry`)

* **`TileGameObject`** — UI-независимый объект на сетке. Сам хранит свои ассеты по состояниям (`assets={'idle': ..., 'walk': ...}`), поддерживает многоклеточный размер (`footprint`), гладкое движение по маршруту (`move_along`) с авто-перепланированием при блокировке (`auto_replan`) и битовую маску изменений `_dirty_mask` для оптимизации рендера.
* **`EntityRegistry`** — реестр всех объектов мира с двусторонним пространственным индексом (`_cell_index`), обеспечивающий выборку по клетке (`at_cell`) и прямоугольнику экрана (`query_rect`) за O(1).

---

## 6. Поиск пути (`game_engine/worlds/tile/pathfinding/`)

* **`path_finder.py`** — базовый абстрактный класс `GridPathfinderA` (4/8 направлений, запрет срезания углов, учет тумана войны).
* **`algorithms.py`** — готовые алгоритмы: `BFSPathfinder` (невзвешенный), `AStarPathfinder` (оптимальный по весам), `DijkstraPathfinder` (поиск в радиусе очков действия `reachable_cells`), `GreedyPathfinder` (быстрое преследование).
* **`world_adapter.py` (`WorldPathfinder`)** — связывает алгоритмы с активной картой `TileWorld` и динамическими препятствиями из `EntityRegistry`.

---

## 7. Шпаргалка: как создать новую игру за 4 шага

```python
from dataclasses import dataclass
from game_engine.protocols import WorldEvent
from game_engine.world import WorldCommand
from game_engine.worlds.tile.tile_world import TileWorld
from game_engine.worlds.tile.tile_game_object import TileGameObject

# 1. Описываем команды и события игры
@dataclass(frozen=True)
class MoveCommand(WorldCommand):
    unit_id: str = ''
    target: tuple[int, int] = (0, 0)

# 2. Наследуемся от TileWorld
class MyGameWorld(TileWorld):
    def first_build_map(self) -> None:
        tmap = self.build_map('main', rows=20, cols=20)
        tmap.add_visual_layer('ground', default=1, tileset={
            1: {'asset': 'grass', 'cost': 1.0},
            2: {'asset': 'rock', 'blocks_move': True},
        })

    def first_spawn(self) -> None:
        self.spawn(TileGameObject(
            entity_id='hero', row=5, col=5, team_id=1, assets={'idle': 'hero_idle'}
        ))

    def handle_command(self, command: WorldCommand) -> None:
        if isinstance(command, MoveCommand):
            unit = self.entities.get(command.unit_id)
            if unit and unit.team_id == command.team:
                self.move_units_to([unit], command.target)

# 3. Создаем мир и подключаем к TileMapView
world = MyGameWorld(selection_enabled=True)
view = TileMapView(world=world, cell_size=40.0)
```
