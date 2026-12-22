## Двери в 3D (`Door3D`)

Класс `Door3D` (`game_kit.worlds.world3d.door3d.Door3D`) — интерактивная 3D-сущность двери с автоматическим обновлением анимации, физическими коллайдерами створок (включая поворотные распашные и револьверные лопасти), поддержкой доводчика, полуоткрытых состояний и выталкивания персонажей.

---

### 1. Поддерживаемые типы (`door_type`)

| Тип | Описание |
| :--- | :--- |
| `swing` | Классическая распашная дверь на петлях (поворачивается на `open_angle`). |
| `slide_side` | Откатная / сдвижная дверь, уезжающая вбок вдоль стены (`slide_dir`). |
| `slide_up` | Подъёмные ворота / жалюзи (уезжают вверх; при частичном открытии под ними можно проползти в приседе). |
| `double_slide` | Двухстворчатая раздвижная дверь (автоматически создаёт вторую зеркальную створку). |
| `revolving` | Вращающаяся револьверная дверь (4 лопасти вокруг центральной оси). |

---

### 2. Параметры и свойства

| Параметр (в манифесте / `__init__`) | Тип | По умолчанию | Описание |
| :--- | :--- | :--- | :--- |
| `door_type` | `str` | `'swing'` | Тип двери (`swing`, `slide_side`, `slide_up`, `double_slide`, `revolving`). |
| `position` / `pos` (или `x, y, z`) | `list[float]` | `(0.0, 0.0, 0.0)` | Мировые координаты центра дверного проёма у основания. |
| `rot_y` / `angle` / `ry` | `float` | `0.0` | Поворот двери вокруг вертикальной оси `Y` в градусах. |
| `axis` | `str` | `''` | Если `'zy'`, автоматически добавляет `+90°` к `rot_y` (удобно для проёмов вдоль оси Z). |
| `width` | `float` | `1.2` | Ширина дверного проёма в метрах. |
| `height` | `float` | `2.2` | Высота двери в метрах. |
| `thickness` | `float` | `0.08` | Толщина полотна створки. |
| `speed` | `float` | `2.5` | Скорость открытия/закрытия (или скорость вращения для `revolving`). |
| `open_angle` | `float` | `90.0` | Угол открытия в градусах для `swing` (`+90` наружу, `-90` внутрь). |
| `swing_away` | `bool` | `False` | Если `True` — маятниковая дверь, всегда открывается в сторону от ближайшего персонажа. |
| `slide_dir` | `float` | `1.0` | Направление сдвига для `slide_side` (`1.0` вправо, `-1.0` влево). |
| `door_closer` | `bool` | `True` | Доводчик: если `True`, заблокированная игроком створка продолжит движение, когда проём освободится; если `False` — останется полуоткрытой. |
| `push_power` | `float` | `0.0` | Сила толкания персонажей (`0.0` — дверь останавливается при касании человека; `> 0.0` — плавно отодвигает с заданной силой). |
| `auto_open` | `bool \| None` | `None` | Автоматическое открытие при приближении персонажа (по умолчанию `True` для `double_slide` и `revolving`, `False` для остальных). |
| `trigger_radius` | `float` | `2.4` | Радиус срабатывания датчика приближения при `auto_open: true`. |
| `progress` / `open_ratio` | `float` | `0.0` | Начальная степень открытия от `0.0` (закрыто) до `1.0` (полностью открыто). |
| `texture` | `str \| Texture` | `None` | Имя текстуры из `AssetManager` или объект `Texture`. |
| `color` | `list[float]` | `(0.55, 0.35, 0.18, 1.0)` | Цвет полотна `(R, G, B, A)` (по умолчанию белый при наличии текстуры). |

#### Полезные свойства экземпляра в рантайме:
* `door.is_open` (`bool`) — целевое состояние (`True` — открывается/открыта, `False` — закрывается/закрыта).
* `door.progress` (`float`) — текущий прогресс открытия `[0.0 .. 1.0]`.
* `door.target_progress` (`float`) — целевой прогресс открытия `[0.0 .. 1.0]`.
* `door.is_jammed` (`bool`) — `True`, если движение створки заблокировано препятствием.

---

### 3. Создание из YAML-манифеста

Двери создаются в секции `spawn` с указанием `entity_type: door` (или автоматически по наличию `door_type`):

```yaml
world:
  type: 3d
  geometry: [
    # Проём в стене под дверь
    { type: doorway, position: [ 0.0, 1.5, -5.0 ], size: [ 3.0, 3.0 ], door_width: 1.4, door_height: 2.2, texture: brick }
  ]

  spawn: [
    # 1. Классическая односторонняя дверь без доводчика
    {
      id: door_room,
      entity_type: door,
      door_type: swing,
      position: [ 0.0, 0.0, -5.0 ],
      width: 1.4,
      height: 2.2,
      open_angle: 90.0,
      swing_away: false,
      door_closer: false,
      texture: wood
    },

    # 2. Полуоткрытые подъёмные ворота (под ними можно проползти в приседе)
    {
      id: gate_garage,
      entity_type: door,
      door_type: slide_up,
      position: [ 4.5, 0.0, -5.0 ],
      width: 2.0,
      height: 2.3,
      progress: 0.55,
      texture: metal
    },

    # 3. Автоматическая раздвижная дверь с силовым приводом
    {
      id: airlock_door,
      entity_type: door,
      door_type: double_slide,
      position: [ 9.0, 0.0, -5.0 ],
      width: 2.0,
      height: 2.3,
      auto_open: true,
      trigger_radius: 2.8,
      push_power: 1.0,
      color: [ 0.55, 0.80, 0.90, 0.85 ]
    }
  ]
```

---

### 4. Программное создание и управление

```python
from asset_kit.manager.asset_manager import AssetManager
from game_kit.worlds.world3d.door3d import Door3D

# 1. Создание двери в коде и добавление в 3D-мир
wood_tex = AssetManager.default().load_texture("wood")
door = Door3D(
    x=0.0,
    y=0.0,
    z=-5.0,
    door_type="swing",
    width=1.4,
    height=2.2,
    open_angle=90.0,
    swing_away=False,
    door_closer=False,
    push_power=0.0,
    texture=wood_tex,
    ry=0.0,
    entity_id="front_door",
)
world.add_entity(door)

# 2. Методы управления дверью в рантайме
door.open()                                    # Полностью открыть (target_progress = 1.0)
door.close()                                   # Полностью закрыть (target_progress = 0.0)
door.toggle()                                  # Переключить открыто / закрыто
door.set_progress(0.45)                        # Плавно приоткрыть на 45%
door.set_progress(0.55, instant=True)          # Мгновенно выставить на 55% (без анимации)
door.interact(peek=True, peek_ratio=0.55)      # Режим «приоткрыть» (55% <-> 0%) или полное открытие (peek=False)

# 3. Быстрое переключение ближайшей к игроку двери через мир
toggled_door = world.toggle_nearest_door(player, max_distance=2.6)
```
