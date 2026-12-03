# 🎨 Архитектура визуальных описаний: YAML → AssetManager → `visual_compiler.py` → `TileMapView`

Этот документ описывает, как декларативные настройки графики из `.tileset`, `.map` и `TileGameObject.assets` превращаются в реальную отрисовку на экране и куда именно вносить правки при добавлении новых визуальных свойств.

---

## 1. Роль модуля и общая схема данных (Pipeline)

**`visual_compiler.py`** — это единый «компилятор визуалов» для всей сцены **`TileMapView`**. Он унифицирует отрисовку **всей сцены целиком** — и статичных слоёв тайловой карты (`TileMap`), и динамических объектов/персонажей/эффектов (`TileGameObject`), сводя любое описание к одному примитиву — **`CanvasLayerPlayer`**.

```text
[ YAML (.tileset / .map) ]  и  [ TileGameObject.assets ]
         │                                │
         ▼                                │
[ AssetManager + TilesetSectionHandler ]  │
   • Парсит YAML в обычный Python dict    │
   • Выносит inline-анимации (`frames:`)  │
     в `__animations__`                   │
   • НЕ создает Kivy-текстуры             │
         │                                │
         └───────────────┬────────────────┘
                         ▼
[ visual_compiler.py (compile_visual_entry / compile_visual_stack) ]
   • Единый «переводчик» для тайлов карты и состояний объектов
   • Резолвит строковые имена (`asset`, `source`, `clip`) в текстуры/регионы/иконки
   • Разбирает цвета (`color`/`tint`), масштабы (`scale`), смещения (`offset`) и кадры
   • Возвращает готовый `CanvasLayerPlayer` (или стек плееров)
                         │
                         ▼
[ TileMapView (рендерер сцены) ]
   • Единообразно рисует `CanvasLayerPlayer` и для клеток сетки, и для объектов
   • Тикает анимации (`player.step(dt)`)
```

### Ключевые выводы для памяти
* **`AssetManager` и `TilesetSectionHandler` не нужно трогать**, когда ты добавляешь в YAML новые визуальные параметры (например, `scale`, `offset`, `flip_x`, `angle`). Они передают словарь дальше прозрачно как обычный `dict`.
* **Вся логика разбора визуальных свойств живёт в одном месте — `visual_compiler.py`.**
* Любое новое свойство, добавленное в `CanvasLayerPlayer` и `compile_visual_entry()`, **автоматически начинает работать сразу везде**: и в `.tileset` / `.map` для клеток карты, и в словаре `obj.assets` для `TileGameObject`.

---

## 2. Что уже поддерживается в YAML и `assets` «из коробки»

Функции `compile_visual_entry()` и `compile_visual_stack()` уже умеют компилировать следующие форматы описания тайла или состояния объекта:

1. **Сплошной цвет (RGB или RGBA):**
   ```yaml
   0: [0.10, 0.12, 0.17, 1.0]
   # или словарём (позволяет добавить offset / scale):
   0: { color: [0.10, 0.12, 0.17, 1.0], scale: 0.95 }
   ```

2. **Любая статичная графика через единый ключ `asset` (или `source`):**
   Компилятор сам определяет тип ресурса через `mgr.resolve_visual(key)`:
   * Одиночная текстура: `{ asset: 'brick_wall' }`
   * Регион из атласа: `{ asset: 'tiles_atlas:brick_wall' }`
   * Векторная иконка MDI с подкраской: `{ asset: 'mdi:tank', color: [0.98, 0.82, 0.18, 1.0] }`
   * Короткая запись парой: `['mdi:flag', [0.88, 0.16, 0.16, 1.0]]`

3. **Зарегистрированный клип анимации (`clip` или `animation`):**
   ```yaml
   4: { clip: 'explosion', loop: false, on_complete: 'hide' }
   ```

4. **Inline-анимация прямо внутри `.tileset` (`frames`):**
   `TilesetSectionHandler` автоматически скомпилирует кадры в клип, а `visual_compiler` создаст анимированный плеер:
   ```yaml
   3: { frames: ['water_01', 'water_02'], fps: 4, loop: true }
   ```

5. **Многослойный «бутерброд» в одной клетке (`compile_visual_stack`):**
   Если передать **список словарей**, клетка или объект отрисует их друг поверх друга по порядку (например, цветной фон + иконка сверху):
   ```yaml
   1:
     - { color: [0.68, 0.28, 0.18, 1.0] }
     - { asset: 'mdi:wall', color: [0.85, 0.42, 0.28, 0.6], scale: 0.85 }
   ```
   > **Важное правило:** нельзя писать `color` и `asset` в одном словаре, если нужен цветной фон под прозрачной иконкой — `color` в том же словаре работает как `tint` (умножение цвета самой иконки). Для комбинации «фон + иконка» всегда используй список из двух словарей!

---

## 3. Чек-лист: как добавить новое визуальное свойство в YAML

Допустим, ты хочешь добавить в `.tileset` и `obj.assets` новое поле — например, **`flip_x: true`** (отражение по горизонтали) или **`rotation: 90`**.

Поскольку `AssetManager` пропустит новое поле в словаре автоматически, нужно сделать всего **3 шага**:

- [ ] **Шаг 1. Добавить поле в датакласс `CanvasLayerPlayer` (`visual_compiler.py`):**
  ```python
  @dataclass(slots=True)
  class CanvasLayerPlayer:
      ...
      flip_x: bool = False
  ```

- [ ] **Шаг 2. Считать это поле из словаря `item` в `compile_visual_entry()` (`visual_compiler.py`):**
  ```python
  flip_x = False
  if isinstance(item, dict):
      ...
      if 'flip_x' in item:
          flip_x = bool(item['flip_x'])
  ```
  *(И передать `flip_x=flip_x` во все `return CanvasLayerPlayer(...)` внутри `compile_visual_entry`).*

- [ ] **Шаг 3. Применить это поле при отрисовке в `TileMapView`:**
  В методе отрисовки `CanvasLayerPlayer` (там, где используются `player.offset` и `player.scale`) учесть `player.flip_x` при расчёте `tex_coords` или трансформации матрицы.

После этих 3 шагов новое свойство заработает сразу во всех `.tileset` файлах, `.map` файлах и состояниях `TileGameObject.assets`.
