## Система управления и ввода в 3D (`Player3DInputController`)

Класс `Player3DInputController` (`game_kit.worlds.world3d.input_controller.Player3DInputController`) — независимый от UI контроллер ввода, который преобразует состояние `InputState` (`input_kit`) в действия 3D-персонажа, камеры и мира: движение в трёх темпах (шаг / бег / присед), обзор мышью (свободный Mouse Look от 1-го лица как в *Half-Life* / *CS* или перетаскивание от 3-го лица), захват и бросок физических предметов, боевой/прицельный режим с зумом, выбор слотов инвентаря, свободный полёт спектатора и просмотр стационарных камер.

---

### 1. Встроенные пресеты режимов (`preset`)

| Пресет | Описание и доступные действия |
| :--- | :--- |
| `'character'` | Стандартный режим управления персонажем: движение (`walk` / `sprint` / `crouch`), прыжок, обзор мышью, взаимодействие и перенос предметов (`use`), боевой/прицельный режим (`aim`), зум и слоты инвентаря (`1..0`). |
| `'spectator'` | Режим свободной камеры / редактора уровня: полёт по горизонтали (`WASD`) и вертикали (`Q/E`) с ускорением (`Shift`) и замедлением (`Ctrl`), вращение камеры и зум. Игровой персонаж не двигается. |
| `'camera_view'` | Режим просмотра стационарной камеры наблюдения или турели: движение персонажа заблокировано, разрешено вращение самой камеры наблюдения, зум (`+/-`) и выход обратно к персонажу по `Escape`. |
| `'locked'` | Полная блокировка ввода (для катсцен, диалогов и модальных окон). |

---

### 2. Действия и клавиши по умолчанию (`DEFAULT_BINDINGS_3D`)

Любое действие можно переопределить через словарь `bindings`:

| Действие (`action`) | Клавиши по умолчанию | Назначение |
| :--- | :--- | :--- |
| `move_forward` | `w`, `up` | Движение / полёт вперёд |
| `move_backward` | `s`, `down` | Движение / полёт назад |
| `move_left` | `a`, `left` | Шаг / полёт влево (стрейф) |
| `move_right` | `d`, `right` | Шаг / полёт вправо (стрейф) |
| `fly_up` | `e` | Подъём вверх (в режиме `spectator`) |
| `fly_down` | `q` | Спуск вниз (в режиме `spectator`) |
| `sprint` | `shift`, `lshift`, `rshift` | Быстрый бег (или ускорение полёта в `spectator`) |
| `crouch` | `space`, `c`, `lctrl`, `rctrl` | Переключение приседа / осторожного шага (или замедление полёта в `spectator`) |
| `jump` | `f` | Прыжок (с учётом скорости разбега) |
| `use` | `e` | Взаимодействие: открыть/закрыть ближайшую дверь или взять/отпустить предмет перед камерой |
| `toggle_view` | `v` | Переключение вида камеры (`first_person` ↔ `third_person`) |
| `next_camera` | `tab` | Циклическое переключение между целями из `controller.watch_targets` |
| `exit_camera` | `escape` | Выход из режима просмотра камеры (`camera_view`) обратно к персонажу |
| `zoom_in` / `zoom_out` | `=`, `+` / `-`, `_` | Плавное приближение / отдаление FOV камеры |
| `slot_1` .. `slot_0` | `1` .. `9`, `0` | Выбор слота инвентаря (`0..9`) в `actor.slots` и `actor.props['active_slot']` |

**Действия мыши:**
* **Движение мыши в `first_person`:** свободный обзор (Mouse Look без удержания кнопок) с автоматическим скрытием и центрированием курсора в окне (Pointer Lock) и синхронизацией горизонтального поворота персонажа (`actor.ry`).
* **ЛКМ (удержание в `third_person` / `orbit` / `spectator`):** вращение камеры вокруг цели или в пространстве.
* **ЛКМ (клик при переносе предмета):** бросок удерживаемого объекта вперёд с импульсом `throw_impulse`.
* **ПКМ (удержание в `character`):** прицельный / боевой режим (`aim_mode = True`, сужение угла обзора до `aim_fov`, замедление шага до `aim_speed` и перевод анимации в стойку `'aim'`).

---

### 3. Основные параметры `Player3DInputController`

| Параметр | Тип | По умолчанию | Описание |
| :--- | :--- | :--- | :--- |
| `preset` | `str` | `'character'` | Начальный пресет управления (`'character'`, `'spectator'`, `'camera_view'`, `'locked'`). |
| `bindings` | `dict \| None` | `None` | Пользовательский словарь переопределения клавиш (`{ action: ('key1', 'key2') }`). |
| `walk_speed` | `float` | `3.2` | Скорость обычной ходьбы (м/с). |
| `sprint_speed` | `float` | `6.2` | Скорость бега при зажатом `sprint` (м/с). |
| `crouch_speed` | `float` | `1.6` | Скорость передвижения в приседе / осторожном режиме (м/с). |
| `aim_speed` | `float` | `1.8` | Скорость шага в прицельном режиме (м/с). |
| `fly_speed` | `float` | `6.0` | Базовая скорость свободного полёта камеры в режиме `'spectator'` (м/с). |
| `mouse_sensitivity` | `float` | `0.12` | Чувствительность поворота камеры при перетаскивании мышью (от 3-го лица). |
| `mouse_look_fp` | `bool` | `True` | Включить свободный обзор мышью без зажатия кнопок в режиме `'first_person'`. |
| `invert_y` / `invert_x` | `bool` | `False` | Инверсия вертикальной (авиа-режим) и горизонтальной осей мыши. |
| `grab_distance` | `float` | `2.6` | Максимальная дистанция взаимодействия с дверями и захвата предметов (в метрах). |
| `hold_distance` | `float` | `1.7` | Дистанция, на которой захваченный предмет удерживается перед камерой. |
| `throw_impulse` | `float` | `9.5` | Сила броска удерживаемого предмета при нажатии ЛКМ. |
| `default_fov` / `aim_fov` | `float` | `65.0` / `42.0` | Стандартный угол обзора и угол обзора при прицеливании (ПКМ). |

#### Полезные свойства и методы в рантайме:
* `controller.set_preset(name)` — мгновенно переключить режим управления (`'character'`, `'spectator'`, `'camera_view'`, `'locked'`).
* `controller.set_bindings(custom_dict)` — обновить раскладку клавиш в рантайме.
* `controller.held_entity` — ссылка на предмет, который персонаж сейчас держит в руках (`None`, если руки пусты).
* `controller.release_held_entity(throw=False, cam=None)` — отпустить или бросить удерживаемый предмет.
* `controller.watch_targets` — список целей/камер для переключения по клавише `Tab` (например, `[player, sec_cam_1, None]`).

---

### 4. Использование в декларативном UI (`Scene3dView`)

Виджет `Scene3dView` (`ui_kit.game.world3d.scene3d_view.Scene3dView`) уже содержит встроенный экземпляр `view.controller` и автоматически проверяет фокус окна (`Window.focus`), чтобы управление не срабатывало при переключении в другие окна:

```yaml
# 1. Игровой режим от 3-го / 1-го лица
Scene3dView:
  id: game_view
  manifest: scene_3d
  follow_entity_id: player
  camera_mode: third_person
  control_preset: character
  mouse_sensitivity: 0.12
  fp_mouse_sensitivity: 0.05
  invert_y: false

# 2. Режим редактора / свободного полёта без персонажа
Scene3dView:
  id: editor_view
  manifest: scene_3d
  camera_mode: free
  control_preset: spectator
  camera_speed: 8.0
```

---

### 5. Подключение и настройка контроллера

Есть два способа работы с `Player3DInputController`: через готовый виджет `Scene3dView` (рекомендуется) и вручную в собственном игровом цикле.

#### Вариант А: Через виджет `Scene3dView` (автоматический режим)
Виджет `Scene3dView` **уже содержит** встроенный контроллер `view.controller` и сам обновляет его каждый кадр через `Engine.loop`. Писать свой игровой цикл не нужно — достаточно настроить параметры `view.controller`:

```python
from ui_kit.game.world3d.scene3d_view import Scene3dView

# 1. Создаём виджет (он сам загрузит сцену и запустит игровой цикл)
view = Scene3dView(
    manifest="scene_3d",
    follow_entity_id="player",
    camera_mode="third_person",
    control_preset="character",
)

# 2. При необходимости меняем настройки встроенного контроллера:
view.controller.walk_speed = 3.5
view.controller.sprint_speed = 6.5
view.controller.invert_y = False
view.controller.set_bindings({
    "jump": ("space",),
    "crouch": ("c", "lctrl"),
})

# 3. Задаём список камер для переключения по клавише Tab:
# (Игрок -> Камера охраны -> Свободный полёт спектатора)
player = view.world.entities.get("player")
sec_cam = view.world.entities.get("sec_cam_entrance")
view.controller.watch_targets = [player, sec_cam, None]
```

#### Вариант Б: Ручное подключение (без виджета `Scene3dView`)
Используется только если вы не используете `Scene3dView` и сами управляете `World3D` и циклом `Engine.loop`:

```python
from di.engine import Engine
from game_kit.worlds.world3d.input_controller import Player3DInputController

controller = Player3DInputController(preset="character")

def my_game_loop(dt, input_state):
    # 1. Контроллер считывает клавиши/мышь и задаёт скорость персонажу или камере
    controller.update(dt, world, input_state, actor=player, in_focus=True)
    # 2. Мир просчитывает физику, коллизии и анимации
    world.update(dt)
    # 3. Рендерер синхронизирует 3D-картинку
    renderer.sync()

Engine.loop.set_tick_callback(my_game_loop)
Engine.loop.start()
```

