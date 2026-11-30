# Состояния, наведение (Hover) и эффекты нажатия (Ripple)

Все стилизованные виджеты поддерживают единую систему интерактивных состояний Material Design 3, каскадную блокировку (`disabled`), отслеживание курсора и анимацию волны при клике.

---

## 1. Интерактивные состояния и их приоритет

Виджет автоматически определяет своё текущее визуальное состояние по следующему приоритету (от высшего к низшему):

1. **`pressed`** — кнопка/элемент удерживается (`state == 'down'`).
2. **`disabled`** — виджет или один из его родительских контейнеров заблокирован (`disabled=True`).
3. **`focused`** — элемент в фокусе ввода (`focus=True`).
4. **`selected`** — элемент выбран в списке или группе (`selected=True`).
5. **`hover`** — курсор мыши находится над виджетом (`hover=True`).
6. **`activated`** — текущий активный пункт навигации/вкладки (`activated=True`).
7. **`normal`** — обычное состояние покоя.

```python
# Выделенная и активная кнопки:
item = StyledButton(text='Избранное', style='text-button', selected=True)
nav_btn = StyledButton(text='Главная', style='text-button', activated=True)
```

---

## 2. Наследование блокировки (`disabled`)

Если установить `disabled=True` на родительском контейнере (например, `StyledBoxLayout` или `BoxLayout`), все вложенные стилизованные виджеты автоматически перейдут в визуальное состояние `disabled` (текст и иконки приглушаются до 38% прозрачности, отключаются `hover` и `ripple`):

```python
form_panel = StyledBoxLayout(orientation='vertical', disabled=True)
form_panel.add_widget(StyledButton(text='Сохранить'))  # тоже станет визуально disabled
```

---

## 3. Отслеживание наведения (`track_hover` и `hover`)

* `track_hover=True` — включает автоматическое отслеживание курсора (включено по умолчанию у `StyledButton`, `StyledListItem` и интерактивных контролов).
* Виджеты под открытыми поверх окна меню, диалогами и выпадающими списками, а также внутри скрытых вкладок (`opacity=0`), автоматически не реагируют на `hover`.
* При удалении виджета с экрана подписка на движение мыши снимается автоматически.

```python
# Сделать карточку интерактивной с подсветкой при наведении:
card = StyledBoxLayout(
    style='card',
    track_hover=True,
    hover_color=(1, 1, 1, 0.08),
)
```

---

## 4. Анимация волны при клике (`allow_ripple`)

Свойство `allow_ripple=True` включает круговую волну Material 3, расходящуюся от точки нажатия и аккуратно обрезанную по `border_radius` виджета:

```python
btn = StyledButton(
    text='Нажми меня',
    style='tonal-button',
    allow_ripple=True,
)
```

---

## 5. Переопределение цветов для конкретных состояний

Для каждого состояния можно переопределить цвет фонового слоя, цвет текста/иконки и цвет рамки — как через стиль, так и напрямую в аргументах виджета:

* **Фоновый слой (`*_color`):** `hover_color`, `pressed_color`, `focused_color`, `selected_color`, `activated_color`, `disabled_bg_color`.
* **Текст и иконки (`content_*_color`):** `content_hover_color`, `content_pressed_color`, `content_focused_color`, `content_selected_color`, `content_activated_color`, `content_disabled_color`.
* **Рамка (`*_border_color`):** `hover_border_color`, `pressed_border_color`, `focused_border_color`, `selected_border_color`, `activated_border_color`, `disabled_border_color`.

```python
# Кнопка с кастомным цветом выделения и рамки при активации:
danger_btn = StyledButton(
    text='Удалить',
    selected=True,
    selected_color='error',
    content_selected_color='on_error',
    activated_border_color='error',
)
```
