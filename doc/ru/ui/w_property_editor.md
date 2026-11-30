# `StyledPropertyEditor` — Инспектор свойств

Двухколоночный инспектор свойств (Property Inspector) на базе `StyledWidgetMixin` с перетаскиваемым разделителем колонок, сворачиваемыми секциями, поддержкой тем (`Light` / `Dark`), автоматической локализацией и расширяемым реестром редакторов.

*(Для обратной совместимости доступен алиас `StyledPropertyGrid`).*

---

## Структура модуля

    ui/widgets/property_editor/
    ├── __init__.py                 # Публичный экспорт StyledPropertyEditor
    ├── styled_property_editor.py   # Основной виджет-инспектор
    ├── _property_row.py            # Строка свойства (_PropertyRow) и разделитель (_ColumnDivider)
    ├── _section_body.py            # Контейнер содержимого секции (_SectionBody)
    └── editors/                    # Расширяемый пакет редакторов значений
        ├── __init__.py             # Реестр PropertyEditorRegistry и декоратор @register_editor
        ├── base.py                 # Контекст EditorContext и типы фабрик
        └── builtin_editors.py      # Встроенные редакторы (bool, range, choice, color, text, int, float)

---

## Быстрый старт

    from ui.widgets.layouts import StyledScrollView
    from ui.widgets.property_editor import StyledPropertyEditor

    scroll = StyledScrollView(size_hint=(1, 1), do_scroll_x=False, scroll_timeout=180)
    editor = StyledPropertyEditor(auto_translate=False)

    # 1. Создание секции
    editor.add_section('Внешний вид', icon='palette', collapsed=False)

    # 2. Добавление типизированных свойств
    editor.add_property('title', 'Заголовок', 'Моя панель', kind='text')
    editor.add_property('visible', 'Видимость', True, kind='bool')
    editor.add_property('opacity', 'Прозрачность', 0.85, kind='range', min_val=0.0, max_val=1.0, step=0.05)
    editor.add_property('accent', 'Цвет', (0.4, 0.31, 0.64, 1.0), kind='color')
    editor.add_property('mode', 'Режим', 'Авто', kind='choice', options=['Авто', 'Ручной', 'Отладка'])

    # 3. Подписка на изменения
    editor.value_changed = lambda key, val: print(f'{key} = {val!r}')

    scroll.add_widget(editor)

---

## Встроенные типы редакторов (`kind`)

| `kind` (и алиасы) | Виджет редактора | Возвращаемый тип | Дополнительные параметры |
| :--- | :--- | :--- | :--- |
| `'text'`, `'str'` | `StyledTextInput` | `str` | — |
| `'int'` | `StyledTextInput` (`input_filter='int'`) | `int` | — |
| `'float'` | `StyledTextInput` (`input_filter='float'`) | `float` | — |
| `'bool'`, `'boolean'` | `StyledSwitch` | `bool` | — |
| `'range'`, `'slider'` | `StyledSlider` + числовой индикатор | `int` или `float` | `min_val`, `max_val`, `step` |
| `'choice'`, `'enum'`, `'select'` | `StyledDropdown` | `Any` | `options=['A', 'B']` или `[{'text': '...', 'value': ...}]` |
| `'color'`, `'rgba'` | Плашка цвета + кнопка HEX (`StyledColorDialog`) | `tuple[float, float, float, float]` | — |

---

## Публичное API `StyledPropertyEditor`

### Свойства (Kivy Properties)
- `split_ratio: float` *(по умолчанию `0.42`)* — пропорция ширины левой колонки (название свойства) к правой (редактор), от `0.2` до `0.8`. Меняется перетаскиванием вертикального разделителя мышью.
- `value_changed: Callable[[str, Any], None] | None` — коллбэк, вызываемый при изменении любого свойства пользователем.

### Методы
- `add_section(title, *, icon='', allow_folding=True, collapsed=False) -> StyledSection`
  Добавляет заголовок секции и переключает контекст добавления последующих свойств внутрь неё.
- `add_property(key, label, value=None, *, kind='text', options=None, min_val=0.0, max_val=100.0, step=0.0, auto_translate=None, editor_widget=None, **extra) -> _PropertyRow`
  Создаёт строку свойства в текущей секции. Если передан готовый виджет в `editor_widget`, использует его вместо фабрики из реестра.
- `get_value(key: str, default: Any = None) -> Any`
  Возвращает текущее значение свойства по ключу `key`.
- `set_value(key: str, value: Any) -> None`
  Программно обновляет значение свойства и синхронизирует состояние его UI-редактора (без повторного вызова `value_changed`).
- `clear_properties() -> None`
  Полностью очищает все секции, строки и сохранённые значения.

---

## Добавление собственных редакторов

Чтобы добавить новый тип редактора (например, `vec2` или `file`), достаточно создать новый `.py`-файл в папке `ui/widgets/property_editor/editors/` и зарегистрировать фабрику декоратором `@register_editor(...)`. Реестр автоматически импортирует все модули из этой папки при первом обращении.

    # ui/widgets/property_editor/editors/vec2_editor.py
    from kivy.metrics import dp
    from kivy.uix.boxlayout import BoxLayout
    from ...styled_text_input import StyledTextInput
    from . import EditorBuildResult, EditorContext, register_editor

    @register_editor('vec2', 'point')
    def build_vec2_editor(ctx: EditorContext) -> EditorBuildResult:
        guard = {'syncing': False}
        x_val, y_val = ctx.value if ctx.value else (0.0, 0.0)

        box = BoxLayout(orientation='horizontal', spacing=dp(6), size_hint=(1, 1))
        inp_x = StyledTextInput(text=str(x_val), input_filter='float', multiline=False, theme=ctx.theme)
        inp_y = StyledTextInput(text=str(y_val), input_filter='float', multiline=False, theme=ctx.theme)

        def _emit(*_args):
            if guard['syncing']:
                return
            try:
                ctx.on_change((float(inp_x.text or 0), float(inp_y.text or 0)))
            except ValueError:
                pass

        inp_x.bind(text=_emit)
        inp_y.bind(text=_emit)
        box.add_widget(inp_x)
        box.add_widget(inp_y)

        def _setter(v):
            guard['syncing'] = True
            inp_x.text = str(v[0])
            inp_y.text = str(v[1])
            guard['syncing'] = False

        return box, _setter
