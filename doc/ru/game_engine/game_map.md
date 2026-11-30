# Игровой модуль: Карта, Сущности мира и Спрайты (`TileMap`, `TileGameObject`, `StyledGameMap`, `UISprite`)

Игровой модуль разделён на два независимых слоя:
1. **`game_engine` (симуляция мира без импорта Kivy):** `TileMap`, `TileGameObject`, `PhysicsGameObject`, поиск пути и туман войны по командам.
2. **`ui.game` (визуализация и ввод на базе `StyledWidgetMixin`):** `StyledGameMap`, `TileMapAdapter`, `UISprite`, `StyledSprite`.

---

## 1. Модель мира: `TileMap`

`TileMap` хранит единый упорядоченный стек именованных слоёв (`kind='tile'` и `kind='object'`), реестр игровых сущностей, пространственную сетку занятости (`blocks_cell`), туман войны по командам и ленивый поиск пути.

### Создание карты и слоёв
Слои сортируются по `(z_index, порядок добавления)`. Тайловые слои (`kind='tile'`) выделяют 2D-сетку и участвуют в расчёте проходимости и обзора; объектные слои (`kind='object'`) хранят правила жизненного цикла для сущностей (например, `auto_clean=True` для эффектов).

```python
from game_engine.world import TileMap

tmap = TileMap(rows=25, cols=45)

# 1. Тайловые слои (проходимость и блокировка обзора настраиваются на уровне слоя)
tmap.add_layer(
    'terrain',
    kind='tile',
    default='grass',
    z_index=0,
    move_costs={'grass': 1.0, 'road': 0.5, 'swamp': 2.8},
)
tmap.add_layer(
    'walls',
    kind='tile',
    default=0,
    z_index=1,
    blocks_move=True,
    blocks_vision=True,
)
tmap.set_cell('walls', 5, 8, 1)

# 2. Объектный слой с автоудалением завершённых анимаций (для VFX, взрывов, снарядов)
tmap.add_layer('vfx', kind='object', z_index=10, auto_clean=True)
```

### Поиск пути (`tmap.find_path`)
Поиск пути загружается лениво только при первом вызове `find_path` (в играх вроде «Сапёра» патфайндеры не тратят память).

```python
res = tmap.find_path(
    start=(2, 2),
    goal=(10, 20),
    algo='astar',               # 'astar' | 'dijkstra' | 'bfs' | 'greedy'
    diagonal=True,              # разрешить диагональные шаги
    allow_corner_cutting=False,
    team='player',              # учитывать туман войны команды (или None)
    allow_unexplored=True,      # разрешить прокладку маршрута в неразведанную область
    track_visited=False,        # сохранять проверенные клетки в res.visited
)

if res.found:
    print(res.path, res.cost)
```

### Туман войны (Fog of War) и тик симуляции
* Константы видимости: `FOG_UNEXPLORED = 0`, `FOG_EXPLORED = 1`, `FOG_VISIBLE = 2`.
* Вызов `tmap.tick(dt)` автоматически очищает завершённые эффекты (`tmap.clean()`), двигает все объекты и инкрементально пересчитывает туман войны только для команд, чьи юниты сменили клетку:
  ```python
  fog_diffs = tmap.tick(dt)
  fog = tmap.fog_grid(team='player')
  ```

---

## 2. Сущности мира: `TileGameObject` и `PhysicsGameObject`

`TileGameObject` не зависит от Kivy-виджетов, накапливает изменения в битовой маске `_dirty_mask` (`DIRTY_POS`, `DIRTY_TRANSFORM`, `DIRTY_ANIM`, `DIRTY_VISUAL`), управляет состояниями анимаций (`assets`), накладными слоями (`overlay_layers`) и встроенной навигацией.

### Пресеты типов объектов (`entity_type` и флаги `is_unit`, `is_building`, `is_effect`)

| `entity_type` | Выделение кликом | Выделение в отряд | Блокирует клетку | Слой (`z_layer`) |
| :--- | :---: | :---: | :---: | :---: |
| `'unit'` | Да | Да | Нет | `1` |
| `'building'` | Да | Нет (по 1 шт.) | Да | `1` |
| `'resource'` | Да | Нет (по 1 шт.) | Да | `1` |
| `'item'` | Да | Нет (по 1 шт.) | Нет | `0` |
| `'decoration'` | Нет | Нет | Да | `1` |
| `'effect'` | Нет | Нет | Нет | `2` |

### Создание юнита, здания, дерева и эффекта
```python
from game_engine.world import TileGameObject, PhysicsGameObject

# 1. Мобильный юнит со встроенным обходом препятствий и многослойными состояниями
hero = TileGameObject(
    entity_id='hero',
    kind='duck',
    is_unit=True,
    row=2, col=2,
    team='player',
    speed=4.5,
    vision_radius=7,
    facing_mode='flip_tilt',        # 'none' | 'flip_x' | 'rotate' | 'flip_tilt' | 'directional_clips'
    assets={'fly': 'duck'},
    initial_state='fly',
    pass_through_allies=True,       # проходит сквозь союзников (как рабочие в Warcraft)
    lookahead=2,                    # проверка стоящих юнитов на 2 клетки вперёд
)
tmap.add_object(hero)

# Динамическое наложение визуального слоя (например, бафф или щит)
hero.add_overlay({'asset': 'shield_aura', 'scale': 1.2})

# 2. Многоклеточное здание 3x3
barracks = TileGameObject(
    entity_id='barracks_1',
    kind='barracks',
    is_building=True,
    footprint=(3, 3),
    row=6, col=10,
    team='player',
    vision_radius=5,
)
tmap.add_object(barracks)

# 3. Развесистое дерево 3x3: блокирует только ствол внизу по центру, под кроной можно ходить
oak = TileGameObject(
    entity_id='tree_1',
    kind='oak',
    entity_type='decoration',
    footprint=(3, 3),
    solid_cells=[(2, 1)],           # коллизия только в клетке ствола
    row=4, col=15,
)
tmap.add_object(oak)

# 4. Одноразовый эффект взрыва на 3x3 клетки (удаляется автоматически после завершения клипа)
boom = TileGameObject(
    entity_id='boom_1',
    kind='explosion',
    is_effect=True,
    row=5.0, col=5.0,
    scale=3.0,
    assets={'boom': 'explosion'},
    initial_state='boom',
)
tmap.add_object(boom, layer='vfx')

# 5. Физический снаряд / частица
fireball = PhysicsGameObject(
    entity_id='fb_1',
    kind='fireball',
    is_effect=True,
    row=5.0, col=5.0,
    drag=0.5,
    assets=['fireball_loop'],
)
fireball.apply_impulse(12.0, -3.0)
tmap.add_object(fireball, layer='vfx')
```

---

## 3. Спрайты и многослойная анимация: `UISprite` и `StyledSprite`

Оба виджета построены на едином `AssetMixin` и используют универсальное входное свойство **`asset`** (`ObjectProperty`), которое принимает:
- строку (`'duck'`, `'mdi:sword'`, `'banner.png'`),
- нативную текстуру Kivy / `asset_kit.Texture`,
- словарь с настройками воспроизведения (`{'asset': 'explosion', 'loop_count': 1, 'on_complete': 'hide'}`),
- список слоёв (`['body', {'asset': 'fire_aura', 'scale': 1.2}]`), где каждый анимированный слой имеет собственный независимый таймер и цикл.

* **`UISprite`** — лёгкий спрайт с поддержкой 2D-трансформаций (`angle`, `flip_x`, `flip_y`, `scale_x`, `scale_y`), окрашивания (`tint_color`) и детерминированного обновления `update(dt)` (или `auto_update=True` для UI вне карты).
* **`StyledSprite`** — интерактивный спрайт со всеми возможностями `StyledWidgetMixin` (`size_x`, `pos_x`, `border_radius`, `selected`, `selected_color`, `selected_border_color`, `track_hover`, `allow_ripple`).

```python
from ui.game import StyledSprite

sprite = StyledSprite(
    asset=['knight_walk', {'asset': 'hit_spark', 'loop_count': 1, 'on_complete': 'hide'}],
    size_x='64dp',
    size_y='64dp',
    flip_x=False,
    angle=0,
    auto_update=True,
    selected_border_color=(1.0, 0.85, 0.2, 1.0),
)
sprite.bind(on_animation_complete=lambda spr: print('Все конечные слои завершены'))
```

---

## 4. Виртуализированная карта: `StyledGameMap` и `TileMapAdapter`

`StyledGameMap` рендерит только видимые в окне тайлы и объекты (с пулингом виджетов `UISprite` и `StyledSprite`), поддерживает масштабирование колесом/жестом щипка, панорамирование, рамку выделения в стиле Warcraft и прямой игровой цикл `auto_tick=True`.

### Декларативная настройка карты через `TileMapAdapter`
```python
from ui.game.tilemap.styled_game_map import StyledGameMap
from ui.game.tilemap.tile_map_adapter import TileMapAdapter

adapter = TileMapAdapter.create(
    rows=25,
    cols=45,
    active_team='player',
    fog_enabled=True,
    path_algo='astar',
    path_diagonal=True,
    auto_replan=True,
    squad_speed_mode='slowest',     # 'individual' | 'slowest'
)

adapter.add_layer(
    'terrain',
    kind='tile',
    default='grass',
    z_index=0,
    move_costs={'grass': 1.0, 'road': 0.5, 'swamp': 2.8},
    colors={
        'grass': (0.78, 0.91, 0.76, 1.0),
        'road':  (0.86, 0.82, 0.72, 1.0),
        'swamp': (0.62, 0.74, 0.56, 1.0),
    },
)
adapter.add_layer(
    'walls',
    kind='tile',
    default=0,
    z_index=1,
    blocks_move=True,
    blocks_vision=True,
    colors={1: (0.34, 0.38, 0.42, 1.0)},
)
adapter.add_layer('vfx', kind='object', z_index=10, auto_clean=True)

game_map = StyledGameMap(
    adapter=adapter,
    cell_size='48dp',
    min_cell_size='20dp',
    max_cell_size='112dp',
    spacing='1dp',
    selection_mode='multiple',      # 'none' | 'single' | 'multiple'
    box_select_button='left',       # 'left' | 'shift_left' | 'none'
    auto_tick=True,                 # автоматический цикл симуляции 60 FPS
    scale_on_resize=True,           # пропорциональное масштабирование при ресайзе окна
)
```

### Основные свойства и события `StyledGameMap`

| Параметр / коллбэк | Описание |
| :--- | :--- |
| `cell_size`, `min_cell_size`, `max_cell_size` | Текущий размер клетки и пределы зума |
| `spacing` | Толщина зазора сетки (`'0dp'` отключает линии сетки) |
| `auto_fit` | Автоматически вписать всю карту в область просмотра |
| `auto_tick` | Включить встроенный тикер `update(dt)` для симуляции и анимаций |
| `selection_mode` | `'none'` (без выделения), `'single'` (по одному), `'multiple'` (отряды и рамка) |
| `box_select_button` | Какой кнопкой тянуть рамку выделения (`'left'`, `'shift_left'` или `'none'`) — см. ниже |
| `cell_tap` | `fn(game_map, row, col)` — одиночный клик по пустой клетке |
| `cell_long_press` | `fn(game_map, row, col)` — долгое нажатие на клетку |
| `cell_right_click` | `fn(game_map, row, col)` — правый клик по клетке |
| `object_tap` | `fn(game_map, obj)` — клик по игровому объекту |
| `object_right_click` | `fn(game_map, obj)` — правый клик по объекту |



| `object_tap` | `fn(game_map, obj)` — клик по игровому объекту |
| `object_right_click` | `fn(game_map, obj)` — правый клик по объекту |
| `box_select` | `fn(game_map, objs)` — завершение выделения прямоугольной рамкой |

#### Режимы рамки и перетаскивания карты (`box_select_button`)
* **`'left'`** *(по умолчанию, стиль RTS)*: ЛКМ тянет рамку выделения; скролл карты — зажатым колесом мыши (СКМ), `Space + ЛКМ` или скроллбарами.
* **`'shift_left'`** *(удобно для тачпадов и больших карт)*: обычный ЛКМ перетаскивает карту рукой; `Shift + ЛКМ` тянет рамку выделения.
* **`'none'`**: рамка выделения отключена (остаются только клики), ЛКМ всегда перетаскивает карту.

### Управление камерой
```python
game_map.scroll_to_cell(10, 15, animate=True)
game_map.zoom_at(new_cell_size=64, win_pos=(400, 300))
game_map.fit_to_viewport()
```

---

## 5. Управление отрядами (`SquadNavigationMixin` в `TileMapAdapter`)

* **Выделение и команды движения:**
  ```python
  adapter.select_object(hero)                       # выбрать одного юнита
  adapter.select_object(ally, additive=True)        # добавить/убрать союзника (Shift+клик)
  adapter.select_in_box(objs, additive=False)       # выделение рамкой (пустая рамка не сбрасывает отряд)
  adapter.move_selected_to((12, 18))                # отправить отряд с распределением по свободным клеткам
  adapter.clear_selection()                         # снять выделение
  ```
* **Переключение перспективы и тумана войны:**
  ```python
  adapter.active_team = 'enemy'                     # переключить обзор на другую команду
  adapter.fog_enabled = False                       # отключить туман войны (режим редактора/наблюдателя)
  ```

---

## 6. Рецепты для разных жанров

### Стратегия / Тактика (RTS / Turn-Based)
* `selection_mode='multiple'`, `box_select_button='left'`, `fog_enabled=True`.
* Командир и свита связываются по ID (`commander_id` / `minion_ids`) без циклических ссылок.

### Головоломка / «Сапёр» / Рогалик на сетке
* Отключите выделение рамкой и туман войны: `selection_mode='none'`, `fog_enabled=False`, `auto_fit=True`.
* Добавьте слой `'vfx'` с `kind='object', auto_clean=True` и спавните взрыв через `adapter.add_object(boom, layer='vfx')` — анимация проиграется на 3×3 клетки и автоматически удалится с карты.
* Обрабатывайте ходы игрока напрямую в `cell_tap` и `cell_right_click`, обновляя тайлы через `adapter.set_cell('board', r, c, val)`.

### Аркада / Физика в реальном времени
* Используйте `PhysicsGameObject` (`apply_impulse`, `vx`, `vy`, `drag`) с `auto_tick=True` и `is_effect=True` на слое `'vfx'` для снарядов, частиц и взрывов.
