# Документация ядра 2D-тайлового мира (`game_engine.worlds.tile`)

Модуль реализует UI-независимую (headless) симуляцию двумерного тайлового мира на базе `NumPy`. Ядро полностью отвязано от фреймворка отрисовки (Kivy) и подходит для RTS, RPG, Tower Defense, градостроительных симуляторов и пошаговых/кликовых головоломок (Сапёр, тактика).

---

## 1. Общая архитектура и слои

Система разделена на четыре независимые зоны ответственности:

```text
+------------------------------------------------------------+
|  Presentation / UI (Kivy: TileMapView, HUD, Audio)         |
|   * Читает визуальные срезы NumPy и dirty-флаги объектов   |
|   * Вызывает world.tick(dt) и вычитывает world.drain_events|
+-----------------------------+------------------------------+
                              |
+-----------------------------v------------------------------+
|  Simulation Coordinator: World --> TileWorld               |
|   * Управляет игровым временем (dt, pause, time_scale)     |
|   * Связывает карту, реестр сущностей, поиск пути и зоны   |
|   * Хранит команды (TeamManager) и выделение (Selection)   |
+------+----------------------+-----------------------+------+
       |                      |                       |
+------v-------+      +-------v--------+      +-------v------+
|   TileMap    |      | EntityRegistry |      | HazardSystem |
| (2D NumPy)   |      | (Spatial Hash) |      | (NumPy VFX)  |
+--------------+      +----------------+      +--------------+
```

### Структура файлов
* `game_engine/world.py` — абстрактный базовый класс `World` (игровой цикл, пауза, очередь событий).
* `game_engine/teams.py` — `TeamManager`, `TeamConfig`, дипломатия (`Relation.ALLY`, `ENEMY`, `NEUTRAL`).
* `game_engine/selection.py` — `SelectionManager` (одиночное и групповое выделение).
* `game_engine/hazards.py` — `HazardSystem` (векторное затухание яда, огня, дыма, кислоты и расчёт урона).
* `game_engine/worlds/tile/tile_world.py` — `TileWorld(World)` (2D-симуляция).
* `game_engine/worlds/tile/tile_map.py` — `TileMap` (2D NumPy-сетка, битовые маски, многоуровневость, туман войны).
* `game_engine/worlds/tile/tile_object.py` — `TileGameObject` и `TilePhysicsGameObject`.
* `game_engine/worlds/tile/registry.py` — `EntityRegistry` (пространственный индекс с поддержкой многоклеточных зданий).
* `game_engine/worlds/tile/pathfinding/world_adapter.py` — `WorldGridView` и `WorldPathfinder`.

---

## 2. Базовый цикл мира (`World` и `TileWorld`)

`TileWorld` управляет всеми подсистемами через единый шаг симуляции `tick(dt)`.

### Основные методы `TileWorld`
* `tick(dt: float)` — продвигает мировое время на `dt * time_scale` (если `paused == False`) и запускает `update(scaled_dt)`.
* `spawn(entity)` / `despawn(entity_id)` — регистрация и удаление объектов из мира и выделения.
* `emit(event)` / `drain_events() -> list` — очередь событий кадра. Механика складывает события (`EntityDamagedEvent`, `EntityDiedEvent`, `HazardDamageEvent`), а слой UI/звука забирает их в конце кадра через `drain_events()`.
* `select_at_point(row, col, team_id=...)` — одиночное выделение по клику.
* `select_in_world_rect(r0, c0, r1, c1, team_id=..., additive=False)` — групповое выделение рамкой (`Box Selection`) с учётом флага `group_selectable`.
* `query_path(start, goal, domain='ground', ...)` / `find_path(...)` — поиск маршрута с учётом рельефа, домена движения и динамических препятствий.

### Пример инициализации мира

```python
from game_engine.hazards import HazardSystem
from game_engine.worlds.tile.pathfinding.algorithms import AStarPathfinder
from game_engine.worlds.tile.pathfinding.world_adapter import WorldPathfinder
from game_engine.worlds.tile.tile_map import TileMap
from game_engine.worlds.tile.tile_world import TileWorld

tmap = TileMap(rows=64, cols=64, fog_enabled=True, hazards_enabled=True)
hazards = HazardSystem(ttl_step_interval=1.0)

world = TileWorld(
    tmap,
    team_count=2,
    hazard_updater=hazards.update,
)
world.pathfinder = WorldPathfinder(tmap, world.entities, AStarPathfinder(diagonal=True))

# В игровом цикле (60 FPS):
world.tick(1.0 / 60.0)
for event in world.drain_events():
    print('Событие кадра:', event)
```

---

## 3. Карта `TileMap` (2D NumPy)

`TileMap` разделяет данные на три категории, чтобы рендерер не тратил время на служебные массивы:
1. **`visual_layers` (`np.uint16` / `np.uint8`)** — визуальные слои тайлов, отсортированные по `z_index` (`ground`, `decor`, `roof`).
2. **`data_layers` (`np.uint8`)** — невидимые расчётные слои (`height`, `slope_mask`, `hazard_type`, `hazard_ttl`, `hazard_power`).
3. **`bit_layers` (`np.uint8`, упаковка 8 клеток в 1 байт)** — булевы маски `collision`, `air_collision`, `ramps`, `vision_block`.

### Автоматические правила слоёв (`LayerRule`)
При создании визуального слоя можно задать правила проходимости, обзора и стоимости движения. При каждом вызове `set_tile`, `set_cells` или `fill_rect` карта автоматически пересчитывает битовые маски и стоимости:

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

### Мульти-доменная навигация (Суша, Вода, Подводный мир, Воздух)
Карта поддерживает независимые матрицы стоимости `move_cost_layers` для разных сред:
* `'ground'` — наземные юниты;
* `'naval'` — надводные корабли;
* `'submarine'` — подводные лодки (проходят только по глубокой воде);
* `'air'` — авиация (игнорирует наземные коллизии и обрывы).

```python
import math

tmap.add_movement_domain('naval', default_cost=math.inf)
tmap.add_movement_domain('submarine', default_cost=math.inf)
tmap.add_movement_domain('air', default_cost=1.0)

# Делаем глубоководный канал в строках 10..20
tmap.set_move_cost_rect(10, 0, 20, 63, math.inf, domain='ground')
tmap.set_move_cost_rect(10, 0, 20, 63, 1.0, domain='naval')
tmap.set_move_cost_rect(10, 0, 20, 63, 1.0, domain='submarine')
```

### Многоуровневость высот, обрывы и пандусы

```python
height = tmap.add_data_layer('height', dtype='uint8', default=0)
height[5:15, 5:15] = 1  # Возвышенность уровня 1

# Шаг с уровня 0 на уровень 1 запрещён (обрыв):
assert tmap.can_traverse_step(5, 4, 5, 5, domain='ground') is False

# Ставим пандус/лестницу в (5, 5) — проход открыт:
tmap.set_bit('ramps', 5, 5, True)
assert tmap.can_traverse_step(5, 4, 5, 5, domain='ground') is True
```

### Командный туман войны (3 состояния + Line of Sight)
* `TileMap.FOG_UNEXPLORED (0)` — неразведанная область;
* `TileMap.FOG_EXPLORED (1)` — разведанная территория вне текущего обзора;
* `TileMap.FOG_VISIBLE (2)` — активная зона видимости с трассировкой лучей (алгоритм Брезенхэма по маске `vision_block`).

У каждого юнита с `vision_radius > 0` при вызове `world.tick(dt)` автоматически обновляется туман его команды (`world.last_fog_diffs[team_id]`).


## 4. Игровые объекты (`TileGameObject` и `TilePhysicsGameObject`)

`TileGameObject` представляет любую сущность на карте: юнита, многоклеточное здание, предмет, декорацию или визуальный эффект.

### Ключевые возможности
* **Реактивные характеристики (`props`):** словарь `_TrackedProps` автоматически устанавливает бит `DIRTY_VISUAL` при изменении любого ключа (`unit.props['hp'] = 80`), чтобы рендерер обновлял только изменившиеся объекты.
* **Батчинг визуальных изменений (`_dirty_mask`):** битовые флаги `DIRTY_POS`, `DIRTY_TRANSFORM`, `DIRTY_ANIM`, `DIRTY_VISUAL` позволяют виду (`TileMapView`) перестраивать только затронутые инструкции холста.
* **Режимы ориентации (`facing_mode`):**
  * `'none'` — ориентация не меняется;
  * `'flip_x'` — зеркалирование по горизонтали при движении влево/вправо;
  * `'rotate'` — поворот спрайта на угол движения `angle`;
  * `'flip_tilt'` — зеркалирование по X + наклон;
  * `'directional_clips'` — автоматический выбор 8-направленных анимаций (`walk_up`, `walk_down_right`, `idle_left`) с авто-зеркалированием `left -> right` через `flip_x = True`.
* **Встроенный планировщик таймеров на `dt`:** методы `schedule_once(delay, cb)` и `schedule_interval(interval, cb)` работают от симуляционного времени мира и не зависят от Kivy `Clock`.
* **Временные эффекты (`lifetime`):** если задать `lifetime=0.6`, объект автоматически выставит `destroyed = True` по истечении времени и будет удалён из `TileWorld`.

### Пример создания юнита, здания и таймера

```python
from game_engine.worlds.tile.tile_object import TileGameObject

# 1. Юнит с 8-направленной анимацией и радиусом обзора
hero = TileGameObject(
    entity_id='knight_1',
    kind='knight',
    team_id=1,
    row=5.0,
    col=5.0,
    speed=3.5,
    movement_domain='ground',
    vision_radius=6,
    facing_mode='directional_clips',
    assets={
        'walk_right': 'knight_walk_r',
        'idle_right': 'knight_idle_r',
        'walk_up':    'knight_walk_u',
        'idle_up':    'knight_idle_u',
    },
    props={'hp': 120.0, 'max_hp': 120.0},
)

# Вешаем отложенное действие на самого юнита (без Kivy Clock)
hero.schedule_once(2.0, lambda obj, w: obj.props.update(buff='haste'))

# Отправляем юнита по маршруту
path = world.find_path((5, 5), (12, 18), ignore_entity_id=hero.entity_id)
hero.move_along(path, on_arrive=lambda obj: print(f'{obj.entity_id} прибыл!'))
world.spawn(hero)

# 2. Многоклеточное здание (занимает 2x3 клетки в EntityRegistry)
barracks = TileGameObject(
    entity_id='barracks_1',
    kind='barracks',
    entity_type='building',
    team_id=1,
    row=10.0,
    col=10.0,
    footprint=(2, 3),
)
world.spawn(barracks)
```

### Физическое тело (`TilePhysicsGameObject`)
Наследник `TileGameObject` для снарядов, мячей и отбрасывания с поддержкой скорости `(vx, vy)`, ускорения `(ax, ay)`, сопротивления среды `drag` и импульсов:

```python
from game_engine.worlds.tile.tile_object import TilePhysicsGameObject

grenade = TilePhysicsGameObject(entity_id='grenade_1', row=4.0, col=4.0, mass=1.0, drag=1.5)
grenade.apply_impulse(8.0, -4.0)
world.spawn(grenade)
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

hazards = HazardSystem(ttl_step_interval=1.0, fade_threshold=2)
world = TileWorld(tmap, hazard_updater=hazards.update)

# Накрываем область 3x3 сильным ядом (power=255) на 6 секунд
tmap.apply_hazard_rect(8, 8, 10, 10, hazard_type=HAZARD_POISON, ttl=6, power=255)
```

---

## 6. Рецепты настройки под разные жанры игр

### Рецепт А: Пошаговая / кликовая игра (Сапёр, головоломки)
Отключаем туман войны, зоны эффектов и навигацию — карта занимает минимум памяти:

```python
tmap = TileMap(rows=14, cols=14, fog_enabled=False, hazards_enabled=False, default_move_cost=None)
tmap.add_visual_layer('board', z_index=0, dtype='uint8', default=0)
tmap.add_visual_layer('icons', z_index=1, dtype='uint8', default=0)
world = TileWorld(tmap)

# Спавн одноразового эффекта взрыва на 0.5 секунды
boom = TileGameObject(
    entity_id='boom_1',
    kind='explosion',
    is_effect=True,
    lifetime=0.5,
    row=4.0,
    col=7.0,
    scale=2.6,
    assets={'boom': 'explosion'},
    initial_state='boom',
)
world.spawn(boom)
```

### Рецепт Б: Групповой селект (`Box Selection`) и массовая застройка
```python
# 1. Выделение всех союзных юнитов игрока в рамке (r0..r1, c0..c1)
selected_ids = world.select_in_world_rect(2.0, 2.0, 15.0, 15.0, team_id=1, additive=False)

# 2. Массовая прокладка дороги по выделенному прямоугольнику тайлов
bounds = tmap.clamp_rect(4, 2, 4, 12)
if bounds is not None:
    tmap.fill_rect('ground', *bounds, value=TILE_ROAD)
```
