# Стилизация, цвета и темы в UI

Каждый виджет в `ui` поддерживает единую систему тем, встроенных стилей и переопределения визуальных свойств (фонов, границ, цветов состояний и отступов) — как при создании в Python, так и через `.kv`-разметку или динамически во время работы приложения.

---

## 1. Как задавать цвета

Любое цветовое свойство виджета (`background_color`, `color`, `border_color` и др.) принимает цвет в **четырёх форматах**:

| Формат | Пример | Поведение при смене темы (`light` ↔ `dark`) |
| :--- | :--- | :--- |
| **Токен (роль) из палитры** | `'primary'`, `'on_surface'`, `'secondary_container'` | **Автоматически обновляется** под новую палитру |
| **HEX-строка** | `'#6750A4'`, `'#6750A480'`, `'#F0A'` | Фиксированный цвет |
| **CSS-имя цвета** | `'coral'`, `'steelblue'`, `'crimson'` | Фиксированный цвет |
| **Кортеж / список RGBA (0..1)** | `(0.4, 0.3, 0.6, 1.0)` или `[0.4, 0.3, 0.6, 1.0]` | Фиксированный цвет |

```python
# Токен палитры — сам перекрасится при переключении темы:
btn = StyledButton(text='Сохранить', background_color='tertiary', color='on_tertiary')

# Фиксированные цвета — останутся неизменными в любой теме:
badge = StyledLabel(text='PRO', background_color='crimson', color='#FFFFFF')
box = StyledBoxLayout(border_color=(0.2, 0.6, 1.0, 1.0))
```

---

## 2. Цветовые свойства виджетов

Эти свойства доступны у всех стилизованных виджетов и могут задаваться в конструкторе, напрямую (`widget.prop = ...`) или в `.kv`:

### Базовые цвета фона и рамки
* `background_color` — цвет заливки фона.
* `border_color` — цвет рамки в обычном состоянии.

### Цвета фона по состояниям
* `hover_color` — фон при наведении курсора.
* `pressed_color` — фон при нажатии.
* `focused_color` — фон при фокусе ввода.
* `selected_color` — фон выбранного элемента (`selected=True`).
* `activated_color` — фон активного элемента (`activated=True`).
* `disabled_bg_color` — фон заблокированного виджета (`disabled=True`).

### Цвета рамки по состояниям
* `hover_border_color`
* `pressed_border_color`
* `focused_border_color`
* `selected_border_color`
* `activated_border_color`
* `disabled_border_color`

### Цвета контента (для текстовых и контентных виджетов)
Доступны у виджетов, отображающих текст или иконки (`StyledButton`, `StyledLabel`, `StyledTextInput`, `StyledListItem`, `StyledDropdown`, `StyledComboBox`, `StyledTabItem` и др.). На чистые контейнеры вроде `StyledBoxLayout` не влияют:
* `color` — основной цвет текста и иконки.
* `content_hover_color`
* `content_pressed_color`
* `content_focused_color`
* `content_selected_color`
* `content_activated_color`
* `content_disabled_color`

### Специфичные цветовые свойства
* `tint` — цвет тонирования; поддерживается только в виджетах, работающих с изображениями и иконками (например, `StyledImage`, `StyledIcon`).

---

## 3. Стили (`style`) и ручные переопределения

Свойство `style` задаёт набор визуальных параметров по умолчанию (фон, отступы, скругления, размеры шрифта и иконок).

```python
btn = StyledButton(text='Отмена', style='outlined-button')

# Динамическая смена стиля на лету:
btn.style = 'tonal-button'
```

### Основные встроенные стили (`style`)
* **Пустой стиль (`style=''`)**: отключает оформление (фон и рамку) — удобно для невидимых контейнеров вёрстки.
* **Кнопки**: `'button'`, `'tonal-button'`, `'outlined-button'`, `'text-button'`, `'elevated-button'`, `'round-button'`, `'icon-button'`.
* **Контейнеры и панели**: `'panel'`, `'card'`, `'toolbar'`.
* **Вкладки**: `'tab-item'`, `'tab-item-underline-top'`, `'tab-item-pill'`, `'tab-item-ide'`.

### Приоритет пользовательских настроек
Если ты явно указал свойство при создании виджета или изменил его в коде, оно считается **пользовательским переопределением** и **не затрётся** при смене темы или стиля:

```python
# border_color зафиксирован пользователем:
card = StyledBoxLayout(style='panel', border_color='primary')

# При смене style='card' рамка останется 'primary', остальные свойства обновятся
card.style = 'card'

# Управление переопределениями вручную:
card.set_override('background_color', '#1E1E1E')  # зафиксировать значение
card.clear_override('background_color')           # вернуть значение из текущего стиля
card.clear_overrides()                            # сбросить все ручные правки
card.refresh_overrides()                          # переприменить стиль после сброса
```

*(Также в конструкторе и `set_override` поддерживаются строковые и кортежные метрики: например, `padding='16dp'` или `font_size='14sp'` автоматически конвертируются в пиксели).*

---

## 4. Темы (`Theme`), файлы `.theme` и переключение режимов

Тема определяет цветовую схему (Material Design 3 или плоскую палитру), отступы, типографику и размеры иконок.

### Создание темы в коде
```python
from ui import UI, Theme

# Генерация Material Design 3 палитры из одного базового цвета (seed):
theme = Theme(
    seed='#A48550',          # HEX, RGB(A) или CSS-имя ('teal', 'indigo', ...)
    mode='dark',             # 'light' | 'dark'
    scheme='tonal_spot',     # схема генерации M3
)
UI.apply_theme(theme)
```

### Загрузка темы из ресурсов (`.theme`)
Файлы `.theme` автоматически ищутся в папках `assets/themes` и `resources/themes`. Загрузить и применить тему можно одной строкой:

```python
from ui import UI

# Загрузить и сразу применить тему:
UI.load_theme('soviet_enamel')

# Загрузить и сразу открыть в нужном режиме ('light', 'dark' или True/False):
UI.load_theme('soviet_enamel', mode='light')

# Загрузить без немедленного применения (apply=False):
theme = UI.load_theme('vintage_vfd', apply=False)
```

### Переключение `light` ↔ `dark` для активной темы
Любая тема (как сгенерированная из `seed`, так и кастомная из `.theme`) умеет переключаться между светлым и тёмным режимами на лету с автоматической перерисовкой всех виджетов:

```python
# Через фасад UI:
UI.switch_mode()               # инвертировать текущий режим (light <-> dark)
UI.switch_mode('dark')         # явно включить тёмный режим
UI.switch_mode(is_dark=False)  # явно включить светлый режим

# Или напрямую через объект Theme (работает без зависимостей от Kivy):
Theme.shared.switch_mode()
```

### Секции `light:` и `dark:` в одном `.theme`-файле
Чтобы кастомная тема имела индивидуальные цвета в обоих режимах, в одном `.theme`-файле можно задать отдельные переопределения `seed`, `scheme` и `palette` для `light:` и `dark:`:

```yaml
name: Soviet Enamel
seed: "#B8141E"
mode: dark
scheme: fidelity

light:
  seed: "#B8141E"
  palette:
    primary: "#B8141E"
    secondary: "#8C6218"
    background: "#FAF4EC"
    surface: "#FAF4EC"

dark:
  seed: "#E62E38"
  palette:
    primary: "#E62E38"
    secondary: "#E2BE6D"
    background: "#160E0F"
    surface: "#160E0F"
```
*(Если одна из секций не задана, недостающая палитра будет автоматически сгенерирована из `seed` через Material You).*

### Локальная тема для отдельной панели (наследование)
Любому контейнеру можно назначить собственную тему — **все вложенные в него виджеты автоматически унаследуют её**, если им не задана своя:

```python
dark_theme = Theme(seed='#1565C0', mode='dark')

# Вся панель и все кнопки/лейблы внутри неё станут тёмными:
sidebar = StyledBoxLayout(theme=dark_theme, style='panel')
sidebar.add_widget(StyledButton(text='Кнопка в тёмной зоне'))

# Сброс локальной темы (возврат к общей теме приложения):
sidebar.theme = None
```

> **Важно при смене глобальной темы:** если виджету или контейнеру была явно передана своя тема (`theme=...`), она **фиксируется за ним** и не перезаписывается при вызове `UI.apply_theme(...)` или `UI.switch_mode(...)` (чтобы сохранить локальную стилизацию, например, тёмный сайдбар на светлом экране).
>
> Если тебе нужно перекрасить такой виджет вместе со всем приложением, либо **не передавай `theme=...` при создании** (тогда он сразу будет следовать за глобальной темой), либо обнови его явно:
> ```python
> # Вариант 1: обновить локальную тему вручную
> sidebar.theme = new_theme
>
> # Вариант 2: сбросить локальную тему и вернуться к глобальной
> sidebar.theme = None
> ```
