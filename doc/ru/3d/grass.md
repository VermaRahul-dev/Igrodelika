## Трава и растительность (`FoliageFactory` + `foliage_wind`)

Модуль процедурной растительности (`graphic_kit.g3d.factories.foliage.FoliageFactory`) строит оптимизированные 3D-пучки травы (`grass`), луга и поляны (`grass_patch` / `meadow`), кусты (`bush`) и деревья (`tree`). Для травы автоматически подключается ветровой шейдер `foliage_wind` с затенением у корней (Root AO), просвечиванием на солнце (SSS), сезонной пожухлостью, автоматическим LOD и укладкой на неровный рельеф (`conform`).

---

### 1. Типы геометрии и режимы работы

* **Типы объектов (`type` в секции `geometry:`):**
  * `'grass'` — отдельный компактный кустик травы (`width`, `height`, `blades`).
  * `'grass_patch'` / `'meadow'` — круглая поляна или луг заданного радиуса (`radius`), собираемый из кэшированных тайлов `1×1 м` и автоматически разбиваемый на безопасные чанки (`≤ 60 000` вершин на меш).
  * `'bush'` — низкополигональный кустарник (`radius`, `height`).
  * `'tree'` — процедурное дерево (`style: 'deciduous' | 'pine'`, `height`, `crown_radius`, `trunk_radius`).

* **Режимы рендеринга травы (`mode`):**
  * `'shader'` *(по умолчанию, если не задана текстура)* — 3D-геометрия отдельных заострённых травинок с широким прикорневым подшёрстком и ветровым шейдером `foliage_wind`.
  * `'textured'` *(автоматически при указании `texture`)* — перекрёстные карточки с альфа-вырезом текстуры.

* **Режимы укладки на рельеф (`conform` для `grass_patch`):**
  * `'flat'` *(по умолчанию)* — плоский газон на высоте `position.y` (мгновенно кэшируется в `BaseModelFactory._mesh_cache`).
  * `'surface'` — обтекание рельефа: травинки повторяют высоту земли и меш-коллайдеров гор/холмов (`collider: mesh`), отсекая слишком крутые обрывы (`max_slope`).
  * `'top'` — укладка только поверх возвышенностей (вершины скал, плато, крыши зданий), без заполнения земли вокруг.

---

### 2. Параметры и свойства (`grass_patch` / `grass`)

| Параметр (в манифесте / фабрике) | Тип | По умолчанию | Описание |
| :--- | :--- | :--- | :--- |
| `radius` | `float` | `3.5` | Радиус поляны `grass_patch` в метрах. |
| `density` | `float` | `100.0` | Плотность травы — количество травинок на `1 м²` (рекомендуется `80–160` вблизи и `30–65` для холмов). |
| `count` | `int` | `None` | Необязательное общее число пучков на поляну (если указано, переопределяет `density`). |
| `blade_width` | `float` | `0.012` | Ширина основания одной травинки в метрах (`0.011–0.016` вблизи, `0.024–0.045` на дальнем плане). |
| `height` / `tuft_height` | `float` | `0.36` | Средняя высота травинок в метрах. |
| `width` / `tuft_width` | `float` | `0.65` | Ширина одиночного куста `grass` в метрах. |
| `blades` | `int` | `14` | Количество травинок в одиночном кусте `grass`. |
| `color` | `list` | `[0.28, 0.62, 0.26, 1.0]` | Основной цвет свежей зелёной травы в формате RGBA. |
| `dryness` | `float` | `0.0` | Степень сезонности / пожухлости травы от `0.0` (сочная зелень) до `1.0` (сухая трава). |
| `dry_color` | `list` | `[0.72, 0.60, 0.26, 1.0]` | Оттенок пожухлых кончиков травы (по умолчанию соломенно-охристый). |
| `conform` | `str` | `'flat'` | Режим укладки на рельеф: `'flat'`, `'surface'` (склоны и холмы) или `'top'` (только верхние площадки). |
| `max_slope` | `float` | `48.0` | Максимальный угол уклона поверхности в градусах (`0..90`), на котором растёт трава при `conform: surface/top`. |
| `lods` | `bool` | `r >= 12.0` | Автоматическая генерация 3 уровней детализации (LOD 0 / 1 / 2) и дистанционного отсечения для крупных полян. |
| `lod_distances` | `list[float]` | `[32.0, 62.0]` | Дистанции переключения на `LOD 1` и `LOD 2` в метрах (отсчитываются с учётом радиуса поляны). |
| `max_draw_distance` | `float` | `105.0` | Максимальная дистанция отрисовки поляны при включённом `lods`. |
| `seed` | `int` | `21` | Зерно генератора случайных чисел для детерминированного рисунка травы. |
| `shader` | `str` | `'foliage_wind'` | Шейдер травы (по умолчанию назначается автоматически для `grass` и `grass_patch`). |
| `solid` | `bool` | `false` | Коллизия для травы по умолчанию отключена (`false`), чтобы персонаж свободно проходил сквозь неё. |

#### Шейдерные uniform-параметры (`foliage_wind`):
* `u_time` (`float`) — время анимации ветра (синхронизируется из `SkyDome3D.cycle.elapsed_time`).
* `u_wind_speed` (`vec2`) — вектор скорости и направления ветра из `SkyDome3D`.
* `u_wind_strength` (`float`) — амплитуда покачивания верхушек (плавно затухает на дистанции `8..28 м`, убирая мерцание на горизонте).
* `u_dryness` (`float`) и `u_dry_color` (`vec4`) — сезонность и цвет сухой травы (передаются из `part.shader_uniforms`).

---

### 3. Создание из YAML-манифеста

Трава и луга добавляются в секцию `geometry` мира. Если используется `conform: surface` или `conform: top`, целевой холм/гора должны иметь `collider: mesh` и стоять в списке **выше** `grass_patch`:

```yaml
world:
  type: 3d
  ground_y: 0.0
  geometry: [
    # 1. Подложка земли в тон прикорневой тени травы
    { type: ground_disk, radius: 110.0, color: [ 0.16, 0.34, 0.14, 1.0 ], uv_scale: 0.20, solid: false },

    # 2. Холм с меш-коллайдером (обязательно выше grass_patch с conform: surface)
    { type: mountain, collider: mesh, position: [ 0.0, 0.0, -45.0 ], width: 65.0, height: 18.0, depth: 30.0, color: [ 0.18, 0.36, 0.16, 1.0 ] },

    # 3. Плотный газон вблизи камеры (LOD включится автоматически, т.к. radius >= 12.0)
    {
      type: grass_patch,
      position: [ 0.0, 0.0, 4.0 ],
      radius: 16.0,
      density: 150,
      blade_width: 0.015,
      height: 0.34,
      color: [ 0.25, 0.58, 0.23, 1.0 ],
      dryness: 0.08,
      seed: 11,
      solid: false
    },

    # 4. Травяной покров, повторяющий рельеф холма
    {
      type: grass_patch,
      conform: surface,
      max_slope: 75,
      position: [ 0.0, 0.0, -45.0 ],
      radius: 34.0,
      density: 65,
      blade_width: 0.026,
      height: 0.44,
      color: [ 0.24, 0.56, 0.22, 1.0 ],
      dryness: 0.15,
      seed: 22,
      solid: false
    },

    # 5. Одиночный декоративный кустик осенней травы
    { type: grass, position: [ 2.5, 0.0, 3.0 ], width: 0.75, height: 0.42, blades: 18, dryness: 0.75, solid: false }
  ]
```

---

### 4. Программное создание в коде

```python
from asset_kit.manager.asset_manager import AssetManager
from graphic_kit.g3d.factories.foliage.foliage_factory import FoliageFactory

assets = AssetManager.default()
grass_shader = assets.load_shader("foliage_wind")

# 1. Создание плоской поляны с кэшированием меша
meadow_model = FoliageFactory.grass_patch(
    radius=10.0,
    density=120.0,
    blade_width=0.014,
    tuft_height=0.35,
    dryness=0.12,
    shader=grass_shader,
    color=(0.26, 0.60, 0.24, 1.0),
    seed=42,
)
world.static_models.append((meadow_model, (0.0, 0.0, 0.0), 1.0, 0.0, (0.0, 0.0, 0.0)))

# 2. Создание поляны с укладкой на рельеф мира (SurfaceSampler3D)
hill_grass = FoliageFactory.grass_patch(
    radius=24.0,
    density=65.0,
    blade_width=0.025,
    tuft_height=0.42,
    surface_sampler=lambda lx, lz: world.sample_surface(lx, lz - 45.0, mode="surface", max_slope_deg=75.0),
    shader=grass_shader,
)
world.static_models.append((hill_grass, (0.0, 0.0, -45.0), 1.0, 0.0, (0.0, 0.0, 0.0)))
```
