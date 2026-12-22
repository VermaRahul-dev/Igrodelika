## Небо, смена дня и ночи и погода (`SkyDome3D`)

Класс `SkyDome3D` (`game_kit.worlds.world3d.sky3d.SkyDome3D`) — сущность небесного купола, которая следует за активной камерой по горизонтали и автоматически управляет градиентом неба, движением Солнца и Луны (с фазами и оттенками), звёздами, облачностью и глобальным освещением мира.

---

### 1. Встроенные пресеты

* **Время суток (`time_of_day`):**
  * `'night'` — `0.0` (полночь)
  * `'morning'` — `6.5` (рассвет / утро)
  * `'day'` — `13.0` (день)
  * `'evening'` — `19.0` (закат / вечер)
  * Или любое число в часах от `0.0` до `24.0`.

* **Погода (`weather` / `clouds.preset`):**
  * `'clear'` — ясно (`coverage: 0.15, density: 0.35`)
  * `'partly_cloudy'` — переменная облачность (`coverage: 0.45, density: 0.65`)
  * `'overcast'` — пасмурно (`coverage: 0.80, density: 0.88`)
  * `'storm'` — грозовые тучи (`coverage: 0.96, density: 0.98`)

* **Цвет Луны (`moon_color`):**
  * `'blue'` — холодный голубоватый `(0.78, 0.86, 1.0, 1.0)`
  * `'silver'` — классический серебристый `(0.95, 0.96, 0.98, 1.0)`
  * `'warm'` — тёплый золотистый `(1.0, 0.84, 0.58, 1.0)`
  * `'harvest'` — медово-янтарный `(1.0, 0.72, 0.42, 1.0)`
  * `'blood'` — красный / «кровавая луна» `(1.0, 0.34, 0.24, 1.0)`
  * Или любой цвет в формате RGBA `[R, G, B, A]` / HEX `#RRGGBB`.

---

### 2. Параметры и свойства

| Параметр (в манифесте / `__init__`) | Тип | По умолчанию | Описание |
| :--- | :--- | :--- | :--- |
| `radius` | `float` | `48.0` | Радиус небесного купола в метрах (рекомендуется больше `max_draw_distance` / дальности обзора сцены). |
| `rings` | `int` | `14` | Количество горизонтальных колец сегментации купола. |
| `segments` | `int` | `28` | Количество вертикальных сегментов купола. |
| `below_horizon` | `float` | `0.08` | Доля продолжения купола ниже линии горизонта (`0.0 .. 1.0`, рекомендуется `0.35–0.45` для открытых миров). |
| `shader` | `str` | `'sky3d'` | Имя шейдера неба из `AssetManager` (можно указать свой кастомный шейдер). |
| `shader_uniforms` | `dict` | `None` | Словарь дополнительных uniform-переменных для кастомного шейдера. |
| `texture` | `str \| Texture` | `None` | Необязательная текстура купола. |
| `time_of_day` | `float \| str` | `'day'` | Начальное время суток (`'morning'`, `'day'`, `'evening'`, `'night'` или `0.0..24.0`). |
| `time_scale` | `float` | `0.0` | Скорость течения игрового времени (игровых часов за 1 реальную секунду; `0.0` — время остановлено). |
| `transition_speed` | `float` | `4.0` | Скорость плавного перехода между пресетами времени и погоды. |
| `follow_camera` | `bool` | `True` | Центрировать купол вокруг активной камеры по осям `X` и `Z`. |
| `moon_phase` | `float` | `0.35` | Фаза Луны от `-1.0` до `1.0` (`0.0` — новолуние, `0.35` — полумесяц, `1.0` — полнолуние). |
| `moon_offset_deg` | `float` | `155.0` | Угловое смещение орбиты Луны относительно Солнца в градусах. |
| `moon_inclination_deg` | `float` | `14.0` | Наклон орбиты Луны относительно орбиты Солнца в градусах. |
| `moon_color` | `str \| list` | `'blue'` | Цвет Луны (имя пресета или RGBA). |
| `moon_horizon_tint` | `bool` | `True` | Автоматическое тёплое покраснение Луны при приближении к горизонту. |
| `stars_intensity` | `float` | `1.0` | Яркость процедурных звёзд ночью (`0.0` — отключить звёзды). |
| `weather` | `str` | `None` | Пресет погоды (`'clear'`, `'partly_cloudy'`, `'overcast'`, `'storm'`). |
| `clouds` | `dict` | `{}` | Детальная настройка облаков: `{ coverage, density, wind_speed: [vx, vz], color: [r, g, b, a] }`. |

#### Полезные свойства экземпляра в рантайме:
* `sky.cycle` (`SkyCycle`) — контроллер времени, орбит и погоды (`time_of_day`, `zenith_color`, `horizon_color`, `sun_dir`, `sun_color`, `moon_dir`, `moon_color`, `ambient`, `cloud_coverage`, `cloud_density`).
* `sky.shader_uniforms` (`dict[str, Any]`) — актуальный словарь uniform-параметров, передаваемых в шейдер каждый кадр.

---

### 3. Создание из YAML-манифеста

Небо добавляется в секцию `spawn` мира с `entity_type: sky` (или `sky_dome`):

```yaml
world:
  type: 3d
  spawn: [
    # 1. Ночное небо с полумесяцем, звёздами и лёгкими облаками
    {
      id: sky,
      entity_type: sky,
      radius: 75.0,
      below_horizon: 0.45,
      time_of_day: night,
      time_scale: 0.05,
      moon_phase: 0.35,
      moon_offset_deg: 145.0,
      moon_color: silver,
      stars_intensity: 1.0,
      clouds: {
        coverage: 0.45,
        density: 0.65,
        wind_speed: [ 0.015, 0.008 ]
      }
    }

    # 2. Пример с кастомным шейдером неба
    # {
    #   id: alien_sky,
    #   entity_type: sky,
    #   shader: aurora_sky,
    #   time_of_day: 22.5,
    #   moon_color: blood,
    #   shader_uniforms: { u_aurora_strength: 0.85 }
    # }
  ]
```

---

### 4. Программное создание и управление

```python
from asset_kit.manager.asset_manager import AssetManager
from game_kit.go.components.appearance3d import Appearance3D
from game_kit.worlds.world3d.sky3d import SkyDome3D
from graphic_kit.g3d.factories.model_factory import ModelFactory
from graphic_kit.g3d.factories.sky_factory import SkyFactory

# 1. Создание купола неба в коде и добавление в 3D-мир
assets = AssetManager.default()
sky_shader = assets.load_shader("sky3d")
sky_model = SkyFactory.sky_dome(
    ModelFactory._get_or_create_mesh,
    radius=75.0,
    rings=16,
    segments=32,
    below_horizon=0.45,
    shader=sky_shader,
    name="sky",
)

sky = SkyDome3D(
    entity_id="sky",
    entity_type="sky",
    appearance=Appearance3D(model=sky_model, cast_shadow=False, receive_shadow=False),
    time_of_day="evening",
    time_scale=0.1,
    moon_phase=0.35,
    moon_color="warm",
    cloud_coverage=0.4,
    cloud_density=0.6,
)
world.add_entity(sky)

# 2. Управление временем суток, Луной и погодой в рантайме
sky.set_time("night", smooth=True)                  # Плавный переход к ночи
sky.set_time(6.5, smooth=False)                     # Мгновенно выставить 06:30 утра
sky.set_moon_color("blood", phase=1.0)              # Кровавое полнолуние
sky.set_weather("storm", smooth=True)               # Плавное сгущение грозовых туч
sky.set_weather(0.6, density=0.8, smooth=True)      # Точная настройка плотности облаков
```
