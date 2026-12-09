# Документация ядра 2D-тайлового мира (`game_engine.worlds.tile`)

Модуль реализует UI-независимую (headless) симуляцию двумерного тайлового мира на базе `NumPy`. Ядро полностью отвязано от фреймворка отрисовки (Kivy) и подходит для RTS, RPG, Tower Defense, градостроительных симуляторов и пошаговых/кликовых головоломок (Сапёр, тактика).

---

## 1. Общая архитектура и слои

Система разделена на четыре независимые зоны ответственности:

```text
+------------------------------------------------------------+

|  Presentation / UI (Kivy: TileMapView, HUD, Audio)         |
|   * Читает VisualLayer (срезы NumPy) и dirty-флаги         |
|   * Вызывает world.update(dt) и слушает world.on(Event)    |
+-----------------------------+------------------------------+
                              |
+-----------------------------v------------------------------+

|  Simulation Coordinator: World --> TileWorld               |
|   * Жизненный цикл: build(manifest) -> clear -> spawn      |
|   * Управляет временем (dt, pause, time_scale) и картами   |
|   * Связывает TileMap, EntityRegistry, команды и выделение |
+------+----------------------+-----------------------+------+

       |                      |                       |
+------v-------+      +-------v--------+      +-------v------+

|   TileMap    |      | EntityRegistry |      | HazardSystem |
| (VisualLayer,|      | (Spatial Hash) |      | (NumPy VFX)  |
|  tilesets)   |      |                |      |              |
+--------------+      +----------------+      +--------------+
```

### Структура файлов пакета `game_engine` и `game_engine/worlds/tile`
* `game_engine/world.py` — абстрактный базовый класс `World` (`build`, `clear`, `spawn`, `update`, шина событий и очередь команд).
* `game_engine/registry.py` — `EntityRegistry` (пространственный индекс с поддержкой многоклеточных зданий и фильтрацией по `map_name`).
* `game_engine/teams.py` — `TeamManager`, `TeamConfig`, дипломатия (`Relation.ALLY`, `ENEMY`, `NEUTRAL`).
* `game_engine/selection.py` — `SelectionManager` (одиночное и групповое выделение).
* `game_engine/hazards.py` — `HazardSystem` (векторное затухание яда, огня, дыма, кислоты и расчёт урона).
* `game_engine/worlds/tile/tile_world.py` — `TileWorld(World)` и событие `MapChangedEvent`.
* `game_engine/worlds/tile/tile_map.py` — `TileMap` (фабрика `from_manifest`, 2D NumPy-сетка, `clone_with_size`, сохранение/загрузка в `.npz`).
* `game_engine/worlds/tile/layer/visual_layer.py` — `VisualLayer` (датакласс визуального слоя с `data`, `z_index`, `visible`, `tileset_version` и композицией с `LayerRule`).
* `game_engine/worlds/tile/layer/layer_rule.py` — `LayerRule` (таблица тайлов `tileset`, предкомпиляция стоимостей и блокировки обзора).
* `game_engine/worlds/tile/layer/map_layers.py` — `TileMapLayersMixin` (управление `VisualLayer`, `data_layers` и темами тайлсетов карты).
* `game_engine/worlds/tile/map_navigation.py` — `TileMapNavigationMixin` (мульти-доменная проходимость, высоты/пандусы).
* `game_engine/worlds/tile/map_fog.py` — `TileMapFogMixin` (командный туман войны с трассировкой лучей).
* `game_engine/worlds/tile/tile_navigation_mixin.py` — `TileNavigationMixin` (поиск пути `query_path` / `find_path` и движение отрядов).
* `game_engine/worlds/tile/tile_selection_mixin.py` — `TileSelectionMixin` (выделение точкой и рамкой).
* `game_engine/worlds/tile/tile_object.py` — `TileGameObject` и `TilePhysicsGameObject`.
* `game_engine/worlds/tile/pathfinding/world_adapter.py` — `WorldGridView` и `WorldPathfinder`.

---

## 2. Жизненный цикл, мульти-карты и симуляция (`World` и `TileWorld`)

`TileWorld` наследует декларативный жизненный цикл базового `World` и поддерживает как одиночную карту, так и несколько карт в одном мире (`self.maps`, например `'surface'` и `'dungeon'` или разные проекции одной местности). Активная карта доступна через свойство `world.map`.

### Основные методы `TileWorld`
* `build(manifest: dict | None = None, **overrides)` — единая точка сборки мира:
  1. Вызывает `self.clear()` для полного сброса предыдущего состояния.
  2. Сливает `manifest` с `overrides` и сохраняет конфиг в `self.metadata`.
  3. В `_build_environment(cfg)` создаёт одну или несколько карт (`maps:`) через `_build_single_map`, регистрирует их и активирует стартовую карту (`active_map`) через `set_active_map(map_id)` (эмитит `MapChangedEvent`).
  4. Вызывает `spawn(cfg.get('objects'))` — спавнит сущности из манифеста (включая развёрнутые из `object_types` + `spawn`) через `_create_entity_from_spec` либо вызывает `spawn_default()`.
* `set_active_map(name: str)` / `get_map(name: str | None = None)` — переключение активной карты мира с публикацией `MapChangedEvent`. Сущности с `map_name == ''` (объявленные в корне мира) остаются общими для всех карт, а сущности с конкретным `map_name` (объявленные внутри `maps.<name>`) отображаются, выделяются и блокируют клетки только на своей карте.
* `clear(*, maps=True, entities=True, clear_layers=(), queues=True, reset_time=True)` — полный сброс мира или быстрый рестарт партии на существующей карте (`maps=False, clear_layers=('board', 'icons')`).
* `update(dt: float)` — продвигает время на `dt * time_scale` (если `paused == False`), исполняет команды (`handle_command`), вызывает `update_world(scaled_dt)` и рассылает события (`flush_events()`).
* `add_entity(entity)` / `remove_entity(entity_id)` — регистрация и удаление объектов из мира и выделения.
* `emit_event(event)` / `on(EventType, handler)` / `drain_events()` — шина событий кадра.
* `select_at_point(row, col, team_id=...)` / `select_in_world_rect(...)` — выделение юнитов на активной карте (отключается параметром `selection_enabled=False`).
* `query_path(start, goal, domain='ground', ...)` / `find_path(...)` — поиск маршрута на активной карте с учётом рельефа, домена движения и динамических препятствий.

### Пример инициализации мира

```python
from game_engine.hazards import HazardSystem
from game_engine.worlds.tile.pathfinding.algorithms import AStarPathfinder
from game_engine.worlds.tile.pathfinding.world_adapter import WorldPathfinder
from game_engine.worlds.tile.tile_world import TileWorld

hazards = HazardSystem(ttl_step_interval=1.0)
world = TileWorld(
    team_count=2,
    selection_enabled=True,
    hazard_updater=hazards.update,
)

# Сборка из загруженного .world-манифеста (или с переопределением параметров):
world.build(world_manifest, fog_enabled=True)

# Передаём сам объект `world`, чтобы WorldPathfinder автоматически отслеживал переключение карт:
world.pathfinder = WorldPathfinder(world, world.entities, AStarPathfinder(diagonal=True))

# В игровом цикле (60 FPS):
world.update(1.0 / 60.0)
```

---

## 3. Карта `TileMap`, слои `VisualLayer` и мульти-тайлсеты

`TileMap` разделяет данные на три категории, чтобы рендерер не тратил время на служебные массивы:
1. **`visual_layers` (`dict[str, VisualLayer]`)** — объекты визуальных слоёв, отсортированные по `(z_index, name)`. Каждый `VisualLayer` инкапсулирует 2D-матрицу `data` (`np.uint16`/`np.uint8`), метаданные (`z_index`, `default`, `visible`, `tileset_version`) и композицию с `rule: LayerRule`.
2. **`data_layers` (`dict[str, np.ndarray]`)** — невидимые расчётные слои (`height`, `slope_mask`, `hazard_type`, `hazard_ttl`, `hazard_power`).
3. **`bit_layers` (`dict[str, np.ndarray]`, упаковка 8 клеток в 1 байт)** — булевы маски `collision`, `air_collision`, `ramps`, `vision_block`.

### Мульти-тайлсеты карты и правила слоёв
* Карта хранит все доступные темы бандла в `tmap.tilesets: dict[str, dict]` (например, `ms_light` и `ms_dark`) и имя текущей темы в `tmap.active_tileset`.
* Переключение темы выполняется одним вызовом `tmap.set_tileset('ms_dark')` — карта распределяет таблицы тайлов по своим `VisualLayer`, обновляя `layer.tileset_version` для инвалидации кэша рендерера.
* При программном создании слоя можно сразу передать `tileset` и правила проходимости/обзора:

```python
TILE_EMPTY = 0
TILE_GRASS = 1
TILE_ROAD  = 2
TILE_SWAMP = 3

tmap.add_visual_layer(
    'ground',
    z_index=0,
    default=TILE_GRASS,
    move_costs={
        TILE_GRASS: 1.0,
        TILE_ROAD:  0.5,  # Юниты бегут в 2 раза быстрее
        TILE_SWAMP: 2.5,  # Юниты замедляются
    },
)

tmap.add_visual_layer(
    'trees',
    z_index=1,
    default=TILE_EMPTY,
    blocks_move=True,     # Непроходимо для наземных юнитов
    blocks_vision=True,   # Перекрывает Line of Sight в тумане войны
)
```

### Мульти-доменная навигация, высоты и туман войны
* **Домены движения (`move_cost_layers`)**: независимые матрицы стоимости для `'ground'`, `'naval'`, `'submarine'`, `'air'` (`tmap.add_movement_domain(...)`, `tmap.set_move_cost_rect(...)`).
* **Высоты и пандусы**: слой `height` задаёт уровни возвышенностей (переход через обрыв запрещён без бита в `ramps`).
* **Командный туман войны**: 3 состояния (`FOG_UNEXPLORED = 0`, `FOG_EXPLORED = 1`, `FOG_VISIBLE = 2`) с трассировкой лучей Брезенхэма по маске `vision_block` для всех сущностей с `vision_radius > 0`.
  > **Примечание (TODO):** Фог разделён по командам (`tmap.fog_layers[team_id]`), но в текущей реализации пересчитывается только для активной карты `world.map`. Фоновый пересчёт тумана по всем картам `self.maps` с изоляцией источников обзора по `entity.map_name` вынесен в план доработки.

---

## 4. Игровые объекты (`TileGameObject` и `TilePhysicsGameObject`)

`TileGameObject` представляет любую сущность на карте: юнита, многоклеточное здание, предмет, снаряд, декорацию или визуальный эффект.

### Ключевые возможности
* **Декларативные префабы (`object_types`) и спавн (`spawn_entity`):** объекты описываются в манифесте `.world` / `.object` (с полями `visuals`, `sounds`, `scale`, `footprint`, `navigable`, `facing_mode`, `props`) и создаются через `world.spawn_entity('<type>', row=..., col=...)` или секцию `spawn:` манифеста.
* **Словарь визуалов и звуков (`visuals` и `sounds`):** состояние `state` (по умолчанию `'default'`) автоматически выбирает активный клип/спрайт из `visuals[state]` (с откатом на `visuals['default']`) и проигрывает звук из `sounds[state]` при спавне или смене состояния.
* **Компонентная архитектура (`components`):**
  * `GridNavigator` — движение по сетке и маршрутам (`move_along(path)`, `move_grid_step`, `set_held_direction`). Подключается автоматически при `navigable: true` в манифесте или через `obj.add_component(GridNavigator(...))`.
  * `FacingController` — автоматическая ориентация по вектору движения (`'flip_x'`, `'rotate'`, `'flip_tilt'`, `'directional_clips'`). Подключается при указании `facing_mode` в манифесте или через `obj.add_component(FacingController(...))`.
* **Привязка к карте (`map_name`):** пустая строка `''` делает объект общим для всех карт мира (например, герой при переключении представлений `normal` / `astral`), а имя конкретной карты (например, `'dungeon'`) ограничивает его видимость, выделение и коллизии этой картой.
* **Реактивные характеристики (`props`):** словарь `_TrackedProps` автоматически устанавливает бит `DIRTY_VISUAL` при изменении любого ключа (`unit.props['hp'] = 80`), чтобы рендерер обновлял только изменившиеся объекты.
* **Батчинг визуальных изменений (`_dirty_mask`):** битовые флаги `DIRTY_POS`, `DIRTY_TRANSFORM`, `DIRTY_ANIM`, `DIRTY_VISUAL` позволяют виду (`TileMapView`) перестраивать только затронутые инструкции холста.
* **Встроенный планировщик таймеров на `dt`:** методы `schedule_once(delay, cb)` и `schedule_interval(interval, cb)` работают от симуляционного времени мира и не зависят от Kivy `Clock`.
* **Временные эффекты (`auto_remove` и `lifetime`):** эффекты с `auto_remove: true` автоматически удаляются из мира по окончании однократной анимации или истечении `lifetime`.

### Пример описания в манифесте и спавна в мире

```yaml
# В манифесте .world:
object_types:
  knight:
    entity_type: unit
    speed: 3.5
    vision_radius: 6
    navigable: true
    facing_mode: directional_clips
    visuals:
      default: knight_idle_r
      walk_right: knight_walk_r
      idle_right: knight_idle_r
      walk_up: knight_walk_u
      idle_up: knight_idle_u
    sounds:
      attack: sword_swing
    props: { hp: 120.0, max_hp: 120.0 }

  barracks:
    entity_type: building
    footprint: [2, 3]
    visuals: barracks_building
```

```python
from game_engine.components.grid_navigator import GridNavigator

# 1. Создание сущностей из префабов манифеста:
hero = world.spawn_entity('knight', entity_id='knight_1', team_id=1, row=5.0, col=5.0)
barracks = world.spawn_entity('barracks', entity_id='barracks_1', team_id=1, row=10.0, col=10.0)

# 2. Отложенное действие на самом юните (работает от dt мира без Kivy Clock):
hero.schedule_once(2.0, lambda obj, w: obj.props.update(buff='haste'))

# 3. Отправка юнита по маршруту через компонент GridNavigator:
nav = hero.get_component(GridNavigator)
if nav is not None:
    path = world.find_path((5, 5), (12, 18), ignore_entity_id=hero.entity_id)
    nav.move_along(path, on_arrive=lambda obj: print(f'{obj.entity_id} прибыл!'))
```


### Физическое тело (`RigidBody` и `Collider2D` в `TileGameObject` / `TilePhysicsGameObject`)
Физика поддерживается как напрямую на любом `TileGameObject` через `rigid_body` и `collider` (описывается в префабе манифеста или передаётся при спавне), так и через удобную обёртку `TilePhysicsGameObject` для снарядов, мячей и отбрасывания с поддержкой скорости `(vx, vy)`, ускорения `(ax, ay)`, сопротивления среды `drag` и импульсов:

```yaml
# Декларативный вариант в .world манифесте:
object_types:
  grenade:
    entity_type: projectile
    visuals: grenade_spin
    sounds: { default: throw_whoosh }
    rigid_body: { mass: 1.0, drag: 1.5 }
    collider: { shape: circle, radius: 0.25 }
```

```python
from game_engine.worlds.tile.tile_object import TilePhysicsGameObject

# Спавн по префабу или через TilePhysicsGameObject:
grenade = TilePhysicsGameObject(entity_id='grenade_1', row=4.0, col=4.0, mass=1.0, drag=1.5)
grenade.apply_impulse(8.0, -4.0)
world.add_entity(grenade)
```

---

## 5. Динамические зоны эффектов (`HazardSystem`)

`HazardSystem` обрабатывает облака яда (`HAZARD_POISON`), огня (`HAZARD_FIRE`), дыма (`HAZARD_SMOKE`) и кислоты (`HAZARD_ACID`) с учётом силы заклинания `hazard_power` (`1..255`).

### Как это работает
1. **Наложение зоны:** `tmap.apply_hazard_rect(r0, c0, r1, c1, hazard_type=HAZARD_POISON, ttl=5, power=200)`. При повторном наложении сохраняется максимальная сила `np.maximum` и продлевается время жизни `ttl`.
2. **Векторное затухание:** раз в `ttl_step_interval` секунд система уменьшает `hazard_ttl`, плавно снижает `hazard_power` перед исчезновением (чтобы облако прозрачно таяло в рендере) и обнуляет ячейки при `ttl == 0`.
3. **Урон и иммунитеты:** для каждого юнита система проверяет:
   * домен движения (`affects_air`, `affects_submerged`);
   * пересечение `entity.immune_tags` с `rule.immune_tags` (например, `'mechanical'` не получает урон от яда);
   * скейлинг урона `base_dps * (hazard_power / 255.0) * dt`;
   * автоматически обновляет `entity.props['active_hazard']` и `entity.props['facemod_state']` для портрета в HUD.

```python
from game_engine.hazards import HAZARD_POISON, HazardSystem
from game_engine.worlds.tile.tile_map import TileMap
from game_engine.worlds.tile.tile_world import TileWorld

hazards = HazardSystem(ttl_step_interval=1.0, fade_threshold=2)
world = TileWorld(hazard_updater=hazards.update)

tmap = TileMap(rows=20, cols=20, hazards_enabled=True)
world.register_map('default', tmap)

# Накрываем область 3x3 сильным ядом (power=255) на 6 секунд
tmap.apply_hazard_rect(8, 8, 10, 10, hazard_type=HAZARD_POISON, ttl=6, power=255)
```

---

## 6. Рецепты настройки под разные жанры игр

### Рецепт А: Декларативная игра из `.world`-манифеста (Сапёр, Арканоид, головоломки)
Карта, слои, сетки кирпичей (`grid`), темы (`tilesets`), метаданные (`mines`) и префабы (`object_type` / `object_types`) с графикой `visuals` и звуками `sounds` описываются в `.world`-файле:

```yaml
# Фрагмент minesweeper.world:
shared:
  fog_enabled: false
  tilesets: [ms_light, ms_dark]
  default_tileset: ms_light
  background_shader: radar_grid
  layers:
    board: { z_index: 0, default: 0 }
    icons: { z_index: 1, default: 0 }
  object_type:
    name: explosion
    entity_type: effect
    scale: 2.6
    initial_state: boom
    auto_remove: true
    visuals: explosion
    sounds: explosion
```

```python
class MinesweeperWorld(TileWorld):
    def __init__(self) -> None:
        super().__init__(team_count=1, selection_enabled=False)
        self.core = MinesweeperCore(10, 10, 10)

    def spawn_default(self) -> None:
        mines = int(self.metadata.get('mines', 10))
        self.core = MinesweeperCore(self.map.rows, self.map.cols, mines)

world = MinesweeperWorld()

# 1. Загрузка пресета из AssetManager (создаст TileMap, слои board/icons, префабы и default_tileset)
world.build(assets.load_world_bundle('medium'))

# 2. Быстрый рестарт партии того же размера без пересборки карты и потери тем:
world.clear(maps=False, clear_layers=('board', 'icons'))
world.spawn()

# 3. Переключение темы карты на лету:
world.map.set_tileset('ms_dark')

# 4. Спавн одноразового эффекта взрыва из префаба манифеста (визуал, звук и auto_remove сработают сами):
world.spawn_entity('explosion', row=4.0, col=7.0)
```

### Рецепт Б: Мульти-картовый мир (`surface` + `dungeon`) с `shared`, `object_types` и `spawn`
```python
# В .world-файле объявлены shared, object_types, maps (surface, dungeon) и секция spawn
world.build(assets.load_world_bundle('chapter_1'))

# Переключение героя в подземелье:
hero = world.entities.get('main_hero')
hero.map_name = 'dungeon'
hero.set_cell(3, 5)
world.set_active_map('dungeon')
```

### Рецепт В: Групповой селект (`Box Selection`) и массовая застройка
```python
# 1. Выделение всех союзных юнитов игрока в рамке (r0..r1, c0..c1)
selected_ids = world.select_in_world_rect(2.0, 2.0, 15.0, 15.0, team_id=1, additive=False)

# 2. Массовая прокладка дороги по выделенному прямоугольнику тайлов
bounds = tmap.clamp_rect(4, 2, 4, 12)
if bounds is not None:
    tmap.fill_rect('ground', *bounds, value=TILE_ROAD)
```
