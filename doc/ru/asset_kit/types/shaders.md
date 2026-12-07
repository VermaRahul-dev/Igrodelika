# Шейдеры (`ShaderAsset`) в `asset_kit`

## 1. Назначение и архитектура
Шейдеры в `asset_kit` реализованы как полноценные платформонезависимые ассеты (`ShaderAsset`), отделённые от Kivy/OpenGL:

1. **`ShaderAsset` (`asset_kit/types/shader.py`)** — хранит `name`, исходный код `vertex_source` (`.vert`) и `fragment_source` (`.frag`), словарь дефолтных `uniforms` и поле `native` для скомпилированного объекта рендерера.
2. **`AssetPathResolver` (`asset_kit/path_resolver.py`)** — резолвит категорию `'shaders'` (`assets/shaders/`) с расширениями `.shader`, `.vert`, `.frag`, `.glsl`.
3. **`AssetIO.load_shader()` (`asset_kit/io/asset_io.py`)** — загружает шейдер либо по короткому имени из пары `<name>.vert` + `<name>.frag`, либо из декларативного манифеста `<name>.shader` (`IndentedParser`).
4. **`ShaderSectionHandler` и `ModelSectionHandler` (`asset_kit/bundles/handlers/`)** — поддерживают объявление шейдеров в общих бандлах (`shader:` / `shaders:`) и прямую привязку к 3D-моделям в `.model`-файлах (`shader: skinned3d`).
5. **`AssetManager.load_shader()`** — кэширует шейдеры в `CacheScope.SHARED`, так как шейдерные программы переиспользуются между сценами.

---

## 2. Форматы файлов в `assets/shaders/`

### Вариант А. Пара файлов `<name>.vert` и `<name>.frag`
Достаточно положить два GLSL-файла рядом в `assets/shaders/`:
- `assets/shaders/lit3d.vert`
- `assets/shaders/lit3d.frag`

Загрузка в коде:
```python
shader = assets.load_shader('lit3d')
```

### Вариант Б. Декларативный манифест `<name>.shader`
Позволяет задать нестандартные имена файлов, только фрагментный шейдер (для 2D) и дефолтные `uniform`-параметры (имя шейдера берётся из имени файла `water3d.shader`):
```text
# assets/shaders/water3d.shader
shader:
  vertex: water_wave.vert
  fragment: water_surface.frag
  uniforms:
    u_wave_speed: 1.5
    u_tint: [0.2, 0.6, 0.9, 0.85]
```

> **Вершинный шейдер по умолчанию:**
> * Для 2D-эффектов поле `vertex` можно опустить — Kivy подставит встроенный 2D-вершинный шейдер.
> * Для 3D-моделей необходимо указать `vertex: lit3d.vert` (в планах TODO — добавить поддержку `space: 3d` для автоподстановки дефолтного 3D-вершинного шейдера).

### Вариант В. Несколько шейдеров в одном бандле (`shaders:`)
```text
shaders:
  water3d:
    vertex: water_wave.vert
    fragment: water_surface.frag
  starfield:
    fragment: starfield.frag
    uniforms:
      u_time: 0.0
```

### Вариант Г. Привязка внутри `.model`-бандла
В манифесте модели (`assets/models/mych.model`) достаточно указать имя шейдера — он загрузится автоматически и пропишется в `part.shader` и `part.shader_name`:
```text
mesh: mych
skin: skin
shader: skinned3d
```

---

## 3. Встроенные базовые шейдеры движка
В глобальной папке `assets/shaders/` движка поставляются два базовых шейдера:
- **`lit3d`** — стандартный шейдер для статической 3D-геометрии (`VertexFormat.POS3_NORM_UV`: `vPosition`, `vNormal`, `vTexCoords0`) с направленным освещением, текстурой `texture0` и множителем `color`.
- **`skinned3d`** — шейдер со скелетным скиннингом на GPU (`VertexFormat.POS3_NORM_UV_SKIN`: добавляет атрибуты `vJoints`, `vWeights` и массив матриц костей `uniform mat4 u_bones[64]`).
