# Архитектура миров и игровых объектов (`IgrodelikaTools`)

В движке разделены **данные игры** (манифесты `.world`, `.object`, `.tileset`) и **симуляция** (`World` + `GameObject`).  
Главная цель архитектуры — описывать карты, префабы, стартовую расстановку, визуалы и звуки декларативно в манифестах, оставляя в Python только уникальные правила конкретной игры.

---

## 1. Иерархия классов

### Миры (`game_engine`)
* **`World`** (`game_engine/world.py`) — базовый headless-мир:
  * Хранит реестр сущностей (`self.entities: EntityRegistry`), каталог префабов (`self.object_types`), правила спавна (`self.spawn_specs`), очередь команд (`send_command`) и шину событий (`on` / `off` / `emit_event`).
  * Жизненный цикл: `build(spec)` → `spawn()` → `update(dt)` → `clear()`.
* **`TileWorld`** (`game_engine/worlds/tile/tile_world.py`) — мир с дискретной сеткой (`TileMap`), навигацией, туманом войны и коллизиями тайлов.
* **`World2D`** (`game_engine/worlds/world2d/`) — непрерывный 2D-мир с физикой (`RigidBody`, `Collider2D`) и камерой.
* **`World3D`** (`game_engine/worlds/world3d/world3d.py`) — 3D-мир со сценой, освещением, `Collider3D` и скелетной анимацией.

### Игровые объекты (`GameObject`)
* **`GameObject`** (`game_engine/game_object.py`) — базовая сущность (не зависит от Kivy):
  * Идентификация и теги: `entity_id`, `kind`, `entity_type`, `team`, `team_id`, `tags`, `immune_tags`, `props`.
  * Пространство и физика: `transform` (`Transform`), `rigid_body` (`RigidBody`), `collider` (`Collider2D` / `Collider3D`).
  * Состояние, графика и звук: `state` (по умолчанию `'default'`), `visuals`, `sounds`, `current_visual`, `tint_color`, `visible`, `playing`.
  * Жизненный цикл и компоненты: `age`, `lifetime`, `auto_remove`, `destroyed`, `add_component` / `get_component`.
* **`TileGameObject`** (`game_engine/worlds/tile/tile_object.py`) — объект на тайловой сетке (`row`, `col`, `footprint`, `speed`, `blocks_cell`, `pushable`, опциональный `GridNavigator`).
* **`GameObject3D`** (`game_engine/worlds/world3d/object3d.py`) — 3D-объект (`x`, `y`, `z`, `rx`, `ry`, `rz`, `model`, `animation_state`).

---

## 2. Формат манифеста мира (`.world`)

Файл `.world` поддерживает два режима:
1. **Одиночный мир (плоский)** — ключи `rows`, `cols`, `layers`, `object_types`, `spawn` пишутся прямо в корне файла.
2. **Многоуровневый мир (`worlds:`)** — уровни перечисляются в секции `worlds:`, а общие настройки выносятся в `shared:`.

```yaml
shared:
  fog_enabled: false
  tilesets: [game_light, game_dark]
  default_tileset: game_light
  background_shader: radar_grid

  layers:
    shared: { default: 0 }
    board: { z_index: 0 }
    icons: { z_index: 1 }

  object_types:
    explosion:
      entity_type: effect
      scale: 2.0
      auto_remove: true
      visuals: explosion
      sounds: explosion

worlds:
  level_1:
    label: level.one
    rows: 16
    cols: 16
    spawn:
      - type: player
        id: player
        row: 14
        col: 7
```

---

## 3. Описание префабов (`object_type` / `object_types`)

* Для **одного** префаба используется секция `object_type:` (с ключом `name:` или `kind:`).
* Для **нескольких** префабов используется `object_types:` (словарь префабов или список имён внешних файлов `*.object`).

### Основные поля префаба

| Поле | Тип / Пример | Назначение |
| :--- | :--- | :--- |
| `entity_type` | `unit` / `building` / `projectile` / `pickup` / `effect` / `decoration` | Задаёт пресеты (`z_layer`, `selectable`, `auto_remove: true` для `effect`). |
| `visuals` | `explosion` или `{ default: idle, move: walk }` или `{ default: { color: [1, 1, 1, 1] } }` | Графика по состояниям (спрайт, анимация, MDI-иконка, 3D-модель или цвет). Строка разворачивается в `default` и `initial_state`. |
| `sounds` | `explosion` или `{ boom: explosion, engine: { sound: motor, loop: true } }` | Звук, проигрываемый при спавне или переходе в соответствующий `state`. |
| `initial_state` | `default` / `boom` | Начальное состояние объекта (по умолчанию `default`). |
| `scale` | `1.5` или `[1.0, 0.4]` | Масштаб по обеим осям или `[scale_x, scale_y]`. |
| `footprint` | `[1, 3]` | Размер объекта в клетках `(rows, cols)` для `TileWorld`. |
| `tint_color` | `[0.2, 0.85, 0.95, 1.0]` | RGBA-множитель цвета. |
| `auto_remove` | `true` / `false` | Удалять объект после окончания однократной анимации или `lifetime`. |
| `lifetime` | `2.0` | Время жизни в секундах (для снарядов и временных эффектов). |
| `speed` | `6.0` | Скорость перемещения. |
| `navigable` | `true` | Автоматически подключает компонент `GridNavigator` (поиск пути A* / Dijkstra / BFS). |
| `facing_mode` | `rotate` / `flip_x` / `8dir` | Автоматически подключает `FacingController` для поворота по направлению движения. |
| `pushable` | `true` | Разрешает толкать объект по сетке (головоломки / Sokoban). |
| `blocks_cell` | `true` / `false` | Блокирует клетку для прохода других юнитов. |
| `rigid_body` | `{ mass: 1.0, drag: 0.1 }` | Физическое тело `RigidBody`. |
| `collider` | `{ shape: circle, radius: 0.32 }` / `{ shape: box, size: [1, 0.4] }` | Коллайдер для встроенных событий `CollisionEvent`. |
| `tags` / `props` | `tags: [enemy]` / `props: { hp: 100 }` | Теги фильтрации и пользовательские игровые характеристики. |

---

## 4. Стартовая расстановка (`spawn`)

Объекты из секции `spawn:` создаются автоматически при вызове `world.build(spec)` и `world.spawn()`:

```yaml
spawn:
  # Одиночный объект с фиксированным ID
  - type: paddle
    id: paddle
    row: 16.0
    col: 4.5

  # Группа однотипных объектов по списку координат
  - type: enemy_tank
    cells: [[1, 1], [1, 6], [1, 11]]
```

В коде мира ссылку на заспавненный из манифеста объект можно получить по его `id`:
```python
self.paddle = self.entities.get('paddle')
```

---

## 5. Создание объектов в коде во время игры

Внутри наследников `World` не создавайте экземпляры `TileGameObject(...)` / `GameObject3D(...)` вручную — используйте фабричный метод мира **`spawn_entity`**:

```python
# Спавн по имени префаба из манифеста с переопределением координат/свойств
self.spawn_entity('explosion', row=r, col=c, scale=1.5)
```

Что делает `spawn_entity` автоматически:
1. Находит префаб в `self.object_types` и применяет переданные переопределения (`row`, `col`, `scale`, `tint_color` и др.).
2. Создаёт сущность нужного типа (`TileGameObject`, `GameObject2D` или `GameObject3D`) со всеми компонентами.
3. Регистрирует её в `self.entities` и проигрывает звук начального состояния из `sounds`.
4. Эмитит событие `EntitySpawnedEvent` для рендерера (`TileMapView` / `World3DView`).

---

## 6. Разделение ответственности (MVVM)

* **Манифесты (`.world`, `.object`, `.tileset`)**: карты, слои, префабы, стартовый спавн, визуалы, звуки, баланс (`props`).
* **Мир (`*_world.py`)**: обработка команд (`WorldCommand`), игровая логика, спавн динамических объектов через `spawn_entity`, публикация событий (`WorldEvent`).
* **ViewModel (`*_vm.py`)**: загрузка бандла (`assets.load_world_bundle(...)`), передача команд от UI в мир, подписка на `WorldEvent` и обновление Kivy-свойств интерфейса.
* **View / Screen (`*_screen.py`)**: только виджеты (`TileMapView`, HUD, диалоги) и биндинг к свойствам ViewModel.
