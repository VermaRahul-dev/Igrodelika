# Фоны, рамки, скругления и изображения в UI

Все стилизованные виджеты поддерживают единый набор свойств для оформления контура, заливки, теней и фоновых текстур (включая 9-patch).

---

## 1. Рамки (`border_width` и `border_color`)

Ширина рамки задаётся свойством `border_width` (в пикселях или строковых единицах вроде `'2dp'`). Можно передать одно число для всех сторон, пару `[горизонталь, вертикаль]` или список из 4 значений **`[left, top, right, bottom]`**:

```python
# Одинаковая рамка по всему периметру:
card = StyledBoxLayout(border_width=1, border_color='outline')

# Подчёркивание только снизу (например, для заголовка или поля ввода):
header = StyledBoxLayout(
    border_width=[0, 0, 0, 2],
    border_color='primary',
)
```

### Полезные особенности
* **Автоматический отступ (`padding`):** если у виджета есть `padding`, библиотека сама следит, чтобы внутренний отступ был не меньше толщины рамки — текст и дочерние элементы не наедут на границу.
* **Цвета по состояниям:** помимо `border_color`, можно задать `hover_border_color`, `pressed_border_color`, `focused_border_color`, `selected_border_color`, `activated_border_color` и `disabled_border_color`.

---

## 2. Скругление углов (`border_radius`)

Свойство `border_radius` принимает 1 число (все углы), 2 числа или 4 числа в порядке **`[top_left, top_right, bottom_right, bottom_left]`**:

```python
# Одинаковое скругление всех углов:
btn = StyledButton(text='ОК', border_radius='12dp')

# Скругление только верхних углов (в стиле Material 3 Filled TextField):
field = StyledBoxLayout(
    background_color='surface_container_highest',
    border_radius=[12, 12, 0, 0],
    border_width=[0, 0, 0, 2],
    border_color='primary',
)
```

> **Примечание:** частичные рамки (например, только снизу) автоматически обрезаются по заданному `border_radius`, поэтому уголки всегда остаются аккуратными.

---

## 3. Тень (`elevation`)

Свойство `elevation` (в пикселях / `dp`) добавляет мягкую тень под виджетом (работает, когда не используется фоновое изображение):

```python
floating_card = StyledBoxLayout(
    style='card',
    elevation='4dp',
    border_radius='16dp',
)
```

---

## 4. Фоновые изображения и 9-patch (удобно для игрового UI)

Любой виджет (`StyledButton`, `StyledBoxLayout`, `StyledLabel`) можно оформить текстурой вместо сплошной заливки:

* `background_image` — путь к изображению в обычном состоянии.
* **Картинки по состояниям:** `hover_image`, `pressed_image`, `focused_image`, `selected_image`, `activated_image`, `disabled_image`.
* `background_mode` — режим отрисовки текстуры:
  * `'stretch'` *(по умолчанию)* — растянуть на весь виджет;
  * `'fit'` — вписать по центру с сохранением пропорций;
  * `'center'` — отрисовать по центру в оригинальном размере;
  * `'repeat'` — замостить с сохранением исходного размера тайла;
  * `'tile'` — замостить сеткой `64x64`;
  * `'9patch'` — растягивание по 9-patch (также включается автоматически для файлов `*.9.png`).
* `border_image` / `border_image_border` — путь к 9-patch рамке и отступы нерастягиваемых краёв `[left, top, right, bottom]`.

```python
# Игровая кнопка со спрайтами для состояний и 9-patch:
game_btn = StyledButton(
    text='В БОЙ',
    background_image='ui/btn_normal.9.png',
    hover_image='ui/btn_hover.9.png',
    pressed_image='ui/btn_pressed.9.png',
    disabled_image='ui/btn_disabled.9.png',
    border_image_border=[12, 12, 12, 12],
)
```
