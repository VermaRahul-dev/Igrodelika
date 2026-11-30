# Контейнеры и тулбары (`StyledBoxLayout`, `StyledToolBar`)

## 1. `StyledBoxLayout`

Расширенный аналог `BoxLayout` с поддержкой тем, стилей, выравнивания по обеим осям и компактных шорткатов размеров.

### Основные свойства
* `orientation`: `'horizontal'` | `'vertical'`.
* `justify`: распределение элементов вдоль главной оси — `'start'`, `'center'`, `'end'`, `'space-between'`, `'space-around'`, `'space-evenly'`.
* `align_items`: выравнивание элементов по поперечной оси — `'start'`, `'center'`, `'end'`, `'stretch'`.
* `size_x` / `size_y`: шорткаты размеров — число в dp (`120`), строка с единицами (`'160dp'`, `'50%'`, `'25vw'`), `'auto'` (по содержимому) или `'fill'` / `'stretch'` (растянуть на свободное место).
* `padding` / `spacing`: внутренние отступы и зазор между элементами (принимают числа или строки вроде `'16dp'`).
* `style`: по умолчанию `'panel'` (или `''` для невидимого контейнера вёрстки).

### Пример в Python
```python
from ui import StyledBoxLayout, StyledLabel, StyledButton

row = StyledBoxLayout(
    orientation='horizontal',
    style='panel',
    padding='12dp',
    spacing='8dp',
    align_items='center',
    size_y='auto',
)
row.add_widget(StyledLabel(text='Заголовок', size_x='fill'))
row.add_widget(StyledButton(text='ОК', size_x='auto', size_y=36))
```

---

## 2. `StyledToolBar`

Панель инструментов на базе `StyledBoxLayout` (по умолчанию `style='toolbar'`, высота/ширина `56dp`) с автоматической настройкой кнопок, текста и разделителей.

### Использование в Python
```python
from ui.widgets.styled_tool_bar import StyledToolBar

def on_action(tool_id: str):
    print('Нажат инструмент:', tool_id)

toolbar = StyledToolBar(height='48dp', tool_action=on_action)

# Кнопки автоматически подстраиваются под наличие текста и иконки:
toolbar.add_tool('Сохранить', icon='content-save', tool_id='save')
toolbar.add_tool(icon='undo', tool_id='undo')  # станет компактной icon-button 40x40
toolbar.add_divider()                          # вертикальный разделитель (сам станет горизонтальным при смене orientation)
toolbar.add_text('Готово', fill=True)          # растягиваемый текст статуса
```

### Декларативная вёрстка в `.kv`
Вложенные `StyledButton`, `StyledLabel` и `StyledDivider` настраиваются автоматически через `tool_id` и `tool_action`:

```kv
StyledToolBar:
    height: dp(48)
    tool_action: app.on_tool_action

    StyledButton:
        text: 'Открыть'
        icon: 'folder-open'
        tool_id: 'open'
        style: 'tonal-button'

    StyledDivider:

    StyledLabel:
        text: 'Статус'
        size_x: 'fill'
        size_y: 'fill'
```
