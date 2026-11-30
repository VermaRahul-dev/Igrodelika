# Вкладки и навигация (`StyledTabView`, `StyledTabBar`, `StyledTabPage`)

Библиотека предоставляет набор стилизованных виджетов для организации вкладок в мобильном (Android / Material Design 3) и десктопном (IDE / браузер) стилях:

* **`StyledTabView`** — готовый контейнер «панель вкладок + область переключения окон».
* **`StyledTabBar`** — самостоятельная панель вкладок (наследована от `StyledToolBar`).
* **`StyledTabPage`** — декларативный контейнер страницы для `.kv`-разметки.
* **`StyledTabItem`** — кнопка отдельной вкладки с поддержкой иконок (`icon`), автоперевода (`text` / `auto_translate`), кастомных стилей (`tab_style`) и кнопки закрытия (`closable`).

---

## 1. Быстрый старт в Python (`StyledTabView`)

```python
from ui import StyledBoxLayout, StyledLabel
from ui.widgets.tabs import StyledTabView

tabs = StyledTabView(
    tab_mode='fixed',              # 'fixed' (равная ширина) | 'scrollable' (прокрутка)
    indicator_style='underline',   # 'underline' | 'pill' | 'ide'
    tab_position='top',            # 'top' | 'bottom'
    tab_change_callback=lambda idx: print('Выбрана вкладка:', idx),
    tab_close_callback=lambda idx: print('Закрыта вкладка:', idx),
)

page_1 = StyledBoxLayout(orientation='vertical', style='', padding='16dp')
page_1.add_widget(StyledLabel(text='Содержимое первой вкладки'))

tabs.add_tab(page_1, title='Карта', icon='map-outline')
tabs.add_tab(page_2, title='tabs.settings', icon='cog-outline')
```

---

## 2. Декларативная вёрстка в `.kv`

`StyledTabView` поддерживает два способа описания вкладок в `.kv`:

### Способ А: Через свойство `content`
Метаданные вкладки (`tab_title`, `tab_icon`, `tab_style`, `tab_closable`, `tab_disabled`, `auto_translate`) считываются напрямую с переданных экранов:

```kv
StyledTabView:
    tab_mode: 'scrollable'
    indicator_style: 'underline'
    tab_change_callback: app.on_tab_changed
    content:
        [
            MapScreen(tab_title='Карта', tab_icon='map-outline'),
            FilesScreen(tab_title='tabs.files', tab_icon='folder-outline'),
        ]
```

### Способ Б: Через вложенные `StyledTabPage`

```kv
StyledTabView:
    tab_position: 'bottom'
    indicator_style: 'pill'

    StyledTabPage:
        title: 'nav.world'
        icon: 'earth'
        WorldScreen:

    StyledTabPage:
        title: 'nav.inventory'
        icon: 'bag-personal-outline'
        InventoryScreen:
```

---

## 3. Стили оформления и десктопные закладки IDE

| Параметр | Значения | Описание |
| :--- | :--- | :--- |
| `indicator_style` | `'underline'` *(по умолчанию)* | Акцентная полоска `3dp` в стиле Android / MD3 (снизу при `tab_position='top'`, сверху при `'bottom'`) |
| | `'pill'` | Закруглённая капсула (`secondary_container`) с отступами внутри панели, подходит для нижней навигации |
| | `'ide'` | Десктопная закладка IDE (верхний акцент `primary` + выделенный фон `surface_variant`) |
| `tab_style` | `''` *(по умолчанию)* | Кастомный стиль из `BUILTIN_STYLES`, прокидываемый во все вкладки (можно переопределить на уровне конкретной вкладки) |
| `tab_mode` | `'fixed'` / `'scrollable'` | Растягивать вкладки на всю ширину панели или прокручивать по горизонтали |
| `tab_position` | `'top'` / `'bottom'` | Расположение панели вкладок сверху или снизу от контента |
| `icon_gravity` | `'auto'`, `'left'`, `'top'`, `'right'`, `'bottom'`, `'center'` | В режиме `'auto'`: `'center'` если нет текста, `'left'` для однострочных вкладок; `'top'` автоматически поднимает высоту бара до `64dp` |
| `closable` | `True` / `False` | Отображать кнопку закрытия (`×`) на вкладках и вызывать `tab_close_callback(index)` |

```python
# Пример десктопных вкладок редактора с закрытием (имена файлов не переводятся):
ide_tabs = StyledTabView(
    indicator_style='ide',
    tab_mode='scrollable',
    closable=True,
    tab_height='38dp',
)
ide_tabs.add_tab(code_editor, title='main.py', icon='language-python', auto_translate=False)
```

---

## 4. Коллбэки и программное управление

* `tab_change_callback(index)` — вызывается при переключении активной вкладки.
* `tab_close_callback(index)` — вызывается при нажатии на кнопку закрытия (`×`) вкладки.
* `tabs.current_index = 1` — программное переключение активной вкладки по индексу.
* `tabs.remove_tab(index)` / `tabs.clear_tabs()` — удаление одной или всех вкладок.
