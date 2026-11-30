# UISprite и StyledSprite — Виджеты спрайтов для игр и интерфейса

Модуль `ui/game/ui_sprite.py` предоставляет два готовых Kivy-виджета для отображения одиночных текстур, многослойных композиций, покадровых анимаций и 2D-трансформаций:
- **`UISprite`** — лёгкий игровой спрайт (наследует `CanvasTransformMixin`, `AssetMixin`, `kivy.uix.image.Image`).
- **`StyledSprite`** — интерактивный спрайт с поддержкой тем/стилей, рамок, скругления, hover-состояния и выделения (наследует `StyledWidgetMixin`, `UISprite`).

Оба класса зарегистрированы в `kivy.factory.Factory` и доступны напрямую в `.kv`-разметке.

---

## 1. Сравнение `UISprite` и `StyledSprite`

| Характеристика | `UISprite` | `StyledSprite` |
| :--- | :--- | :--- |
| **Назначение** | Тайлы карты, пули, частицы, декорации, фоновые слои — максимальная лёгкость и скорость в пулах. | Юниты с выделением, карточки, кнопки-спрайты, интерактивные объекты интерфейса. |
| **Графика и анимация (`AssetMixin`)** | Статика, клипы, слои (`asset`), `update(dt)`, `auto_update`. | Полная поддержка `AssetMixin`. |
| **2D-трансформации (`CanvasTransformMixin`)** | `angle` (поворот), `flip_x`, `flip_y`, `scale_x`, `scale_y`. | Полная поддержка `CanvasTransformMixin`. |
| **Стилизация и фон (`StyledWidgetMixin`)** | Нет (рисуется только текстура/слои без подложки и рамок). | Фон (`background_color`), рамка (`border_width`, `border_color`), скругление (`border_radius`), токены темы (`style`). |
| **Интерактивность и выделение** | Базовый `Widget` без hover/press/selected. | `track_hover`, `selected`, `selected_color`, `selected_border_color`, `allow_ripple`, события нажатия. |

---

## 2. `UISprite` — Лёгкий игровой спрайт

`UISprite` объединяет стандартный рендер `Image` с `AssetMixin` и 2D-матрицами `CanvasTransformMixin`:

- **Безопасная работа без текстуры:** если `asset` пустой (`None` или `''`) либо не найден, `UISprite` автоматически выставляет `color = (1, 1, 1, 0)`, чтобы на экране не появлялся белый прямоугольник по умолчанию от `kivy.uix.image.Image`.
- **Единый оттенок (`tint_color`):**
  - В одиночном режиме `tint_color` применяется к базовой текстуре `Image`.
  - В многослойном режиме (`asset=[...]`) базовый `Image` становится полностью прозрачным, а `tint_color` автоматически умножается на цвет каждого слоя.
- **Автоскрытие (`_on_asset_hidden`):** при завершении клипа с `on_complete='hide'` виджет автоматически выставляет `opacity = 0.0`.
- **Режим масштабирования:** по умолчанию используется `fit_mode='contain'` (сохранение пропорций внутри виджета); для тайлов карты обычно задаётся `fit_mode='fill'`.

### Пример использования `UISprite`
```python
# Статический или анимированный спрайт в игровом цикле
unit_sprite = UISprite(
    asset='duck',
    flip_x=True,
    angle=15.0,
    tint_color=(1.0, 0.9, 0.9, 1.0),
)
unit_sprite.update(dt)

# Автономный анимированный спрайт в UI (сам крутит кадры по Clock)
spinner = UISprite(
    asset='loading_spin',
    auto_update=True,
)
```

---

## 3. `StyledSprite` — Интерактивный стилизованный спрайт

`StyledSprite` добавляет к `UISprite` возможности `StyledWidgetMixin` и автоматически перерисовывает канвас при изменении состояния выделения или рамки (`selected`, `selected_color`, `selected_border_color`, `border_width`, `border_radius`).

### Ключевые свойства `StyledSprite`
- `style` (`str`) — имя стиля из активной темы (или `''` для ручной настройки цветов).
- `selected` (`bool`) — флаг выделения объекта (например, выбранный юнит на карте или слот в инвентаре).
- `selected_color` (`Color`) — заливка подложки в состоянии `selected=True`.
- `selected_border_color` (`Color`) — цвет рамки в состоянии `selected=True`.
- `border_width` / `border_radius` — толщина рамки и радиус скругления углов (поддерживают `'2dp'`, `'6dp'` и т.д.).
- `track_hover` (`bool`) — отслеживание наведения курсора мыши.
- `allow_ripple` (`bool`) — эффект волны при клике (для игровых юнитов на карте обычно отключается: `allow_ripple=False`).
- `auto_size` (`bool`) — автоподбор размера под содержимое (для объектов на тайловой карте отключается: `auto_size=False`).

### Пример использования `StyledSprite`
```python
# Интерактивный юнит на тактической карте (как в TileMapAdapter)
unit_view = StyledSprite(
    asset=['paladin_idle', 'holy_aura'],
    style='',
    auto_size=False,
    track_hover=True,
    allow_ripple=False,
    border_radius='6dp',
    border_width='2dp',
    selected=True,
    selected_border_color=(1.0, 0.85, 0.20, 1.0),
    selected_color=(1.0, 0.85, 0.20, 0.18),
)
```

---

## 4. Использование в KV-разметке

```yaml
StyledSprite:
    asset: 'hero_idle'
    size_hint: None, None
    size: '64dp', '64dp'
    flip_x: False
    angle: 0
    selected: True
    border_width: '2dp'
    border_radius: '8dp'
    selected_border_color: 1, 0.85, 0.2, 1
    auto_update: True
    on_animation_complete: root.on_hero_anim_done(self)
```
