## Трава и растительность (`FoliageFactory` + `grass`)

Модуль процедурной растительности (`graphic_kit.g3d.factories.foliage`) разделён на независимые генераторы (`tree.py`, `bush.py`, `grass.py`) под единым фасадом `FoliageFactory`.

Для лугов и полян (`grass_patch` / `meadow`) используется **гибридный конвейер рендеринга**:
1. **GPU Instancing (`Engine.gl.supports_instancing == True`):** создаётся один компактный эталонный пучок трапециевидных травинок (`base_tuft`), а позиции, повороты и масштабы тысяч кустов передаются в `ModelPart.instances` (`shape (N, 5)`) и отрисовываются за **1 Draw Call** через `KivyInstancedBatch` (изолированный в собственном OpenGL VAO).
2. **Static Batching Fallback (`use_instancing: false` или старые GPU):** пучки автоматически склеиваются на CPU в статический меш через `bake_instances_to_mesh`.

---

### 1. Типы геометрии и режимы работы

* **Типы объектов (`type` в секции `geometry:`):**
  * `'grass'` — отдельный компактный кустик травы (`width`, `height`, `blades`).
  * `'grass_patch'` / `'meadow'` — круглая поляна или луг заданного радиуса (`radius`), собираемый из радиальных пучков с непересекающейся раскладкой по спирали Фибоначчи, прикорневой подстилкой и автоматической компенсацией плотности на крутых склонах.
  * `'bush'` — низкополигональный кустарник (`radius`, `height`, модуль `bush.py`).
  * `'tree'` — процедурное дерево (`style: 'deciduous' | 'pine'`, `height`, `crown_radius`, `trunk_radius`, модуль `tree.py`).

* **Режимы рендеринга травы (`mode`):**
  * `'shader'` *(по умолчанию, если не задана текстура)* — 3D-геометрия трапециевидных травинок (4 вершины, 2 треугольника на стебель — исключает субпиксельный алиасинг на кончиках) с широким прикорневым подшёрстком и шейдером `grass` (ранее `foliage_wind`).
  * `'textured'` *(автоматически при указании `texture`)* — перекрёстные карточки с альфа-вырезом текстуры.

* **Режимы укладки на рельеф (`conform` для `grass_patch`):**
  * `'flat'` *(по умолчанию)* — плоский газон на высоте `position.y`.
  * `'surface'` — обтекание рельефа: кусты повторяют высоту земли и меш-коллайдеров гор/холмов (`collider: mesh`), отсекая слишком крутые обрывы (`max_slope`), автоматически добавляя пучки пропорционально растяжению площади склона (`sqrt(1 + slope^2)`) и заглубляя корни на `3.5–4.5 см`.
  * `'top'` — укладка только поверх возвышенностей (вершины скал, плато, крыши зданий), без заполнения земли вокруг.

---

### 2. Параметры и свойства (`grass_patch` / `grass`)

| Параметр (в манифесте / фабрике) | Тип | По умолчанию | Описание |
| :--- | :--- | :--- | :--- |
| `radius` | `float` | `3.5` | Радиус поляны `grass_patch` в метрах. |
| `density` | `float` | `100.0` | Плотность травы — количество травинок на `1 м²` поверхности (на склонах автоматически компенсируется, поэтому одинаковое значение `density` даёт одинаковую густоту на равнине и на горе). |
| `count` | `int \| None` | `None` | Необязательное общее число пучков на поляну (если указано, переопределяет `density`). |
| `blade_width` | `float` | `0.018` | Ширина основания одной травинки в метрах. |
| `height` / `tuft_height` | `float` | `0.36` | Средняя высота травинок в метрах. |
| `width` / `tuft_width` | `float` | `0.55` | Диаметр эталонного куста в `grass_patch` (или ширина одиночного куста `grass`). |
| `blades` | `int` | `16` | Количество травинок в одиночном кусте `grass` (или при явном `count`). |
| `color` | `list` | `[0.28, 0.62, 0.26, 1.0]` | Основной цвет свежей зелёной травы в формате RGBA. |
| `dryness` | `float` | `0.0` | Степень сезонности / пожухлости травы от `0.0` (сочная зелень) до `1.0` (сухая трава). |
| `dry_color` | `list` | `[0.72, 0.60, 0.26, 1.0]` | Оттенок пожухлых кончиков травы (по умолчанию соломенно-охристый). |
| `wind_strength` | `float` | `0.11` | Амплитуда колебаний и пригибания травы на ветру (`0.0` полностью отключает анимацию, делая траву статичной). |
| `conform` | `str` | `'flat'` | Режим укладки на рельеф: `'flat'`, `'surface'` (склоны и холмы) или `'top'` (только верхние площадки). |
| `max_slope` | `float` | `48.0` | Максимальный угол уклона поверхности в градусах (`0..90`), на котором растёт трава при `conform: surface/top`. |
| `use_instancing` | `bool` | `true` | Использовать аппаратный GPU Instancing при наличии поддержки драйвера (`Engine.gl.supports_instancing`). |
| `lods` | `bool` | `r >= 12.0` | Автоматическая генерация 3 уровней детализации (LOD 0 / 1 / 2) и дистанционного отсечения для крупных полян. |
| `lod_distances` | `list[float]` | `[32.0, 62.0]` | Дистанции переключения на `LOD 1` и `LOD 2` в метрах. |
| `max_draw_distance` | `float` | `105.0` | Максимальная дистанция отрисовки поляны при включённом `lods`. |
| `seed` | `int` | `21` | Зерно генератора случайных чисел для детерминированного рисунка травы. |
| `shader` | `str` | `'grass'` | Шейдер травы (по умолчанию назначается автоматически для `grass` и `grass_patch`). |
| `solid` | `bool` | `false` | Коллизия для травы по умолчанию отключена (`false`). |

#### Шейдерные uniform-параметры (`ShaderUniforms` + шейдер `grass`):
Параметры хранятся в типизированном контейнере `part.shader_uniforms` (`ShaderUniforms`) и автоматически сериализуются в GLSL uniforms:
* `time` (`u_time`) — время анимации ветра (синхронизируется из `SkyDome3D.cycle.elapsed_time`).
* `wind_speed` (`u_wind_speed`) — вектор скорости и направления ветра (определяет постоянный пригиб стеблей и жёсткость изгиба).
* `wind_strength` (`u_wind_strength`) — амплитуда покачивания и пригибания травы (порывы затухают до `0.0` на дистанции `2.5..9.0 м`, убирая мерцание вдали; значение `0.0` делает траву полностью неподвижной).
* `dryness` (`u_dryness`) и `dry_color` (`u_dry_color`) — сезонность и цвет сухой травы.
* `procedural_blades` (`u_procedural_blades`) — режим процедурного нарезания травинок в фрагментном шейдере (`0.0` для 3D-геометрии).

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

    # 3. Плотный газон вблизи камеры (GPU Instancing включён по умолчанию)
    {
      type: grass_patch,
      position: [ 0.0, 0.0, 4.0 ],
      radius: 16.0,
      density: 150,
      blade_width: 0.015,
      height: 0.34,
      color: [ 0.25, 0.58, 0.23, 1.0 ],
      dryness: 0.08,
      wind_strength: 0.11,
      seed: 11,
      solid: false
    },

    # 4. Травяной покров на склонах холма (плотность автоматически выравнивается по площади склона)
    {
      type: grass_patch,
      conform: surface,
      max_slope: 80,
      position: [ 0.0, 0.0, -45.0 ],
      radius: 34.0,
      density: 150,
      blade_width: 0.022,
      height: 0.44,
      lods: false,
      color: [ 0.24, 0.56, 0.22, 1.0 ],
      dryness: 0.14,
      seed: 22,
      solid: false
    },

    # 5. Одиночный декоративный кустик статичной осенней травы
    { type: grass, position: [ 2.5, 0.0, 3.0 ], width: 0.75, height: 0.42, blades: 18, dryness: 0.75, wind_strength: 0.0, solid: false }
  ]
```

---

### 4. Программное создание в коде

```python
from asset_kit.manager.asset_manager import AssetManager
from graphic_kit.g3d.factories.foliage.foliage_factory import FoliageFactory

assets = AssetManager.default()
grass_shader = assets.load_shader("grass")

# 1. Создание плоской поляны (GPU Instancing + кэширование эталонного пучка)
meadow_model = FoliageFactory.grass_patch(
    radius=10.0,
    density=140.0,
    blade_width=0.018,
    tuft_height=0.35,
    dryness=0.12,
    wind_strength=0.11,
    shader=grass_shader,
    color=(0.26, 0.60, 0.24, 1.0),
    seed=42,
)
world.static_models.append((meadow_model, (0.0, 0.0, 0.0), 1.0, 0.0, (0.0, 0.0, 0.0)))

# 2. Создание поляны с укладкой на рельеф мира (SurfaceSampler3D)
hill_grass = FoliageFactory.grass_patch(
    radius=24.0,
    density=140.0,
    blade_width=0.020,
    tuft_height=0.42,
    surface_sampler=lambda lx, lz: world.sample_surface(lx, lz - 45.0, mode="surface", max_slope_deg=80.0),
    shader=grass_shader,
)
world.static_models.append((hill_grass, (0.0, 0.0, -45.0), 1.0, 0.0, (0.0, 0.0, 0.0)))
```

<FollowUp>
Документация полностью готова. Напиши, с какой задачи продолжим дальше:
* **Разбор залипания клавиши `Shift`** при беге
* **Метаданные шейдеров (`ShaderUniformSpec` + парсинг `@range`, `@color`, `@label` из GLSL)**
* Или **разделение загрузчика шейдеров (`load_shader_2d` / `load_shader_3d`)**?
</FollowUp>
