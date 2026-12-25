# Руководство по 2D-движку (`World2D` и `Scene2DRenderer`)

## 1. Архитектура и разделение ответственности

2D-подсистема построена по модульному принципу без «божественных классов» и полностью отделена от рендеринга и тайловых игр:

* **`graphic_kit/g2d/renderers/scene2d_renderer.py` (`Scene2DRenderer`)** — чистый слой отрисовки поверх `Graphic2D`. Рисует многослойный параллакс, опциональную `TileMap` (земля под сущностями, крыши над ними), спрайты с 2.5D-сортировкой по глубине (`ground_y` + `jump_z`) и нейтральные отладочные рамки `debug_rects`. Не содержит физической логики.
* **`game_kit/worlds/world2d/world2d.py` (`World2D`)** — лёгкий оркестратор headless-симуляции, связывающий независимые компоненты:
  * **`Environment2D` (`environment2d.py`)** — гравитация, ветер, `ground_y`, коридор глубины `floor_bounds`, фоновое освещение, точечные источники света `PointLight2D`, слои параллакса и опциональная `TileMap`.
  * **`CollisionResolver2D` (`collision_resolver.py`)** — столкновения со статическими AABB-препятствиями, парные столкновения (`circle`, `rect`, `polygon`, `complex`), фильтр 2.5D-глубины `lane_tolerance`, точечные запросы `point_cast(wx, wy)` и генерация рамок `get_debug_rects()`.
  * **`Camera2D` (`camera2d.py`)** — режимы `follow`, `arena_lock`, `dual_target`, `auto_scroll`, `free`, эффект тряски `shake()` и перевод координат `screen_to_world` / `world_to_screen`.
  * **`GameObject2D` (`object2d.py`)** — 2D/2.5D-сущность с поддержкой смены коллайдеров по состоянию анимации (`colliders_by_state`) и прыжков вдоль оси глубины (`jump_25d`).
  * **`Player2DInputController` (`player_controller.py`)** — ввод под жанры (`shooter`, `platformer`, `beatemup`, `gallery`, `spectator`) и механизм вселения в любую сущность (`possess` / `unpossess`).
* **`ui_kit/game/g2d/scene2d_view.py` (`Scene2dView`)** — виджет Kivy, связывающий `World2D`, `Scene2DRenderer`, `Player2DInputController` и `Engine.input`.

---

## 2. Быстрый старт (код приложения)

```python
from kivy.app import App
from backend.kivy.kivy_impl import get_kivy_engine
from game_kit.world.collision_resolver import CollisionEvent
from input_kit.state import InputState
from ui_kit.game.g2d.scene2d_view import Scene2dView

class My2DGameApp(App):
    def build(self) -> Scene2dView:
        get_kivy_engine()
        self.view = Scene2dView(
            manifest='my_level',
            follow_entity_id='player',
            control_preset='platformer',
            on_shoot=self._on_click,
            input_handler=self._on_tick,
        )
        self.view.world.on_collision(self._on_collision)
        return self.view

    def _on_click(self, lx: float, ly: float, hits: list) -> None:
        # hits — список сущностей под курсором (отсортирован от ближних к дальним)
        pass

    def _on_collision(self, ev: CollisionEvent) -> None:
        # ev.entity_a, ev.entity_b, ev.normal, ev.penetration, ev.is_trigger, ev.phase
        pass

    def _on_tick(self, dt: float, state: InputState) -> None:
        if state.is_key_just_pressed('f1'):
            self.view.world.debug_colliders = not self.view.world.debug_colliders
```

---

## 3. Структура YAML-манифеста 2D-мира

```yaml
world:
  type: 2d
  mode: platformer          # 'platformer' | 'beatemup' | 'shooter' | 'fighter' | 'topdown'
  gravity: [0.0, -1150.0]   # Применяется автоматически в режиме 'platformer'
  ground_y: 0.0             # Глобальный пол (опционально)
  floor_bounds: [-180.0, 40.0]  # Ограничение по глубине Y для 2.5D Beat 'em up (опционально)
  lane_tolerance: 24.0      # Допуск по глубине ground_y для ударов в 2.5D (опционально)

  camera:
    mode: follow            # 'follow' | 'arena_lock' | 'dual_target' | 'auto_scroll' | 'free'
    target: player          # ID сущности из spawn
    follow_offset: [90.0, 95.0]
    deadzone: [50.0, 40.0]
    smooth_speed: 8.5
    world_bounds: [-450.0, -120.0, 2450.0, 900.0]

  parallax: [
    # z_layer < 0 — задний план (за сущностями), z_layer >= 0 — передний план (поверх сущностей)
    { id: sky, color: [0.16, 0.28, 0.52, 1.0], z_layer: -40, parallax: 0.0, repeat_x: true, repeat_y: true },
    { id: clouds, visual: mdi:cloud, tint: [1.0, 1.0, 1.0, 0.25], z_layer: -30, parallax_x: 0.15, parallax_y: 0.05, scroll_speed_x: 14.0, width: 340, height: 220, y: 120.0, repeat_x: true, repeat_y: false },
    { id: trees, visual: mdi:pine-tree, tint: [0.14, 0.38, 0.24, 0.88], z_layer: -10, parallax_x: 0.60, parallax_y: 1.0, width: 180, height: 150, y: 0.0, repeat_x: true, repeat_y: false }
  ]

  # Неподвижные 2D-стены и платформы [min_x, min_y, max_x, max_y]
  colliders: [
    [-450.0, -60.0, 2450.0, 0.0],
    [140.0, 95.0, 340.0, 125.0]
  ]

  object_types:
    hero:
      entity_type: unit
      team: player
      team_id: 0
      width: 44
      height: 56
      anchor: bottom_center   # 'bottom_center' | 'center' | 'bottom_left'
      z_layer: 10
      collider: { shape: rect, size: [30.0, 52.0], offset: [0.0, 26.0] }
      rigid_body: { mass: 1.0, drag: 0.0, restitution: 0.0 }
      visuals: mdi:run-fast
      tint_color: '#FFE047'

  spawn: [
    { type: hero, id: player, position: [0.0, 0.0] }
  ]
```

> **Примечание о цветах в YAML:** в inline-словарях `{ ... }` используйте числовые массивы `[r, g, b, a]` или hex-строки в одинарных кавычках `'#FFE047'` (некавыченный `#` воспринимается парсером как начало комментария).

---

## 4. Рецепты под разные 2D-жанры

### 1. Платформер (*Dangerous Dave* / *Mario*)
* `mode: platformer`, `gravity: [0.0, -1150.0]`.
* Пресет контроллера: `control_preset='platformer'` (`A`/`D` — бег с авторазворотом `flip_x`, `Space` — прыжок при `grounded == True`).
* Платформы задаются в `colliders: [[x0, y0, x1, y1], ...]`.

### 2. Космический скроллер / Аркада (*Asteroids* / *Galaga*)
* `mode: shooter`, `gravity: [0.0, 0.0]`.
* Пресет контроллера: `control_preset='shooter'` (движение по `X` и `Y`) или `control_preset='gallery'` (если управление поворотом/тягой пишется вручную).
* Для упругого отскока объектов друг от друга задайте `rigid_body: { mass: 1.0, drag: 0.0, restitution: 1.0 }`.
* Снаряды делайте триггерами (`collider: { shape: circle, radius: 6, is_trigger: true }`, `lifetime: 1.5`, `auto_remove: true`).

### 3. Виртуальный тир (*Duck Hunt*)
* `mode: shooter`, `camera: { mode: arena_lock, world_bounds: [-480, -340, 480, 340] }`.
* Пресет контроллера: `control_preset='gallery'` (камера неподвижна).
* Передние кусты/трава добавляются в `parallax` с `z_layer: 20` (рисуются поверх летящих мишеней с `z_layer: 5`).
* Попадание по клику мыши обрабатывается в `on_shoot(lx, ly, hits)` (или через `world.shoot_at_screen(lx, ly, tag='duck')`).

### 4. 2.5D Beat 'em up (*Golden Axe* / *Streets of Rage*)
* `mode: beatemup`, `floor_bounds: [-220.0, -40.0]`, `lane_tolerance: 22.0`.
* Персонажи ходят по улице (`x` и глубина `ground_y`), а `Scene2DRenderer` автоматически сортирует их по `-ground_y` (кто ниже на экране — тот ближе к камере).
* Прыжок в 2.5D вызывается через `entity.jump_25d(impulse=380.0)` — он изменяет `jump_z`, не меняя `ground_y`, и автоматически рисует тень под бойцом.
* Блокировка экрана на боевой волне: `world.active_camera.lock_arena(min_x, max_x)`.

### 5. 2D-файтинг (*Street Fighter* / *Mortal Kombat*)
* `mode: fighter`, `camera: { mode: dual_target, target: p1, secondary_target: p2, min_zoom: 0.75, max_zoom: 1.25 }`.
* Боевые зоны (hurtbox + вынесенный hitbox удара) настраиваются через `colliders_by_state` в манифесте:
  ```yaml
  colliders_by_state:
    idle:
      shape: rect
      size: [40.0, 90.0]
      offset: [0.0, 45.0]
    punch:
      shape: complex
      parts:
        - { shape: rect, size: [40.0, 90.0], offset: [0.0, 45.0] }
        - { shape: rect, size: [45.0, 20.0], offset: [42.0, 65.0], is_trigger: true }
  ```

---

## 5. События мира и «вселение» в сущности (`possess`)

### Событийная шина (`WorldEvent`)
Не выполняйте разрушение объектов и начисление очков напрямую внутри `on_collision` — отправляйте типизированные события:

```python
@dataclass(frozen=True, kw_only=True)
class EnemyDefeatedEvent(WorldEvent):
    enemy: Any
    points: int

world.on(EnemyDefeatedEvent, on_enemy_defeated)
world.emit_event(EnemyDefeatedEvent(enemy=target, points=100))
```

### Переключение управления на любую сущность (для игры и редактора уровней)
```python
# Вселиться в любую заспавненную сущность (включается управление, камера привязывается)
view.controller.possess(world, npc_entity, preset='platformer', attach_camera=True)

# Выселиться обратно (новая позиция сущности сохраняется, камера переходит в свободный обзор)
view.controller.unpossess(world, fallback_preset='spectator')
```

### Отладка коллайдеров и чистка ресурсов
* `world.debug_colliders = True` — включает отрисовку всех 2D-коллайдеров (синие — статические стены, зелёные — твёрдые тела, красные — триггеры `is_trigger=True`).
* При закрытии экрана/виджета вызывайте `view.cleanup()`, чтобы отписать таймер `Clock`.
