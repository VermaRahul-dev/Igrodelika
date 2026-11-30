## `StyledPopup` — модальные диалоговые окна

`StyledPopup` — базовый модальный диалог в стиле Material 3 с заголовком, произвольным содержимым (`content_widget`), нижней панелью кнопок (`actions`) и встроенной поддержкой автоматической локализации.

---

### Основные свойства и параметры `__init__`

| Параметр | Тип | По умолчанию | Описание |
| :--- | :--- | :--- | :--- |
| `title` | `str` | `''` | Заголовок окна (ключ локализации или обычный текст). |
| `content_widget` | `Widget \| None` | `None` | Виджет, отображаемый в центральной области диалога. |
| `actions` | `list[dict]` | `[]` | Список конфигураций кнопок в футере (выравниваются по правому краю). |
| `show_close_button` | `bool` | `False` | Показывать ли кнопку закрытия `✕` в правом верхнем углу заголовка. |
| `auto_dismiss` | `bool` | `False` | Закрывать ли окно при клике за его пределами или по клавише `Esc`. |
| `size_x` | `float \| str` | `dp(420)` | Ширина диалога (поддерживает метрики `'420dp'`, `'80%'` и т.д.). |
| `size_y` | `float \| str` | `'auto'` | Высота диалога (`'auto'` подстраивается под содержимое, либо фиксированная). |
| `overlay_color` | `tuple` | `(0, 0, 0, 0.45)` | Цвет затемнения фона под модальным окном. |
| `auto_translate` | `bool` | `True` | Автоматический перевод заголовка `title` через `LocalizationMixin`. |

---

### Формат кнопок в `actions`

Каждый элемент списка `actions` — словарь со следующими ключами:

```python
{
    'text': 'dialog.btn.ok',        # Ключ словаря или обычный текст
    'style': 'button',              # Стиль кнопки из темы ('button', 'text-button', 'outlined-button' и др.)
    'auto_translate': True,         # Необязательно: наследуется от popup.auto_translate
    'on_release': lambda dlg: ...,  # Коллбэк при нажатии, принимает экземпляр диалога `dlg`
    'dismiss': True,                # Закрывать ли окно автоматически после вызова on_release (по умолчанию True)
}
```

> **Важно про стили кнопок:** используйте имена стилей, зарегистрированные в вашей теме (например, `'button'` для основной кнопки и `'text-button'` для второстепенной).

---

### Пример 1: Простой информационный или подтверждающий диалог

```python
from kivy.metrics import dp
from ui.dialogs.styled_popup import StyledPopup
from ui.widgets import StyledLabel

body = StyledLabel(
    text='dialog.unsaved_changes.message',
    size_x='fill',
    size_y='auto',
    halign='left',
)

popup = StyledPopup(
    title='dialog.unsaved_changes.title',
    content_widget=body,
    show_close_button=True,
    size_x=dp(400),
    actions=[
        {
            'text': 'dialog.btn.cancel',
            'style': 'text-button',
        },
        {
            'text': 'dialog.btn.confirm',
            'style': 'button',
            'on_release': lambda dlg: save_project(),
        },
    ],
)
popup.open()
```

---

### Пример 2: Создание собственного специализированного диалога (наследование)

Чтобы инкапсулировать форму или виджет (например, выбор цвета или настройки), унаследуйтесь от `StyledPopup` и передайте свой виджет в `content_widget`:

```python
from kivy.metrics import dp
from ui.dialogs.styled_popup import StyledPopup
from ui.widgets import StyledBoxLayout, StyledTextInput

class RenameDialog(StyledPopup):
    def __init__(self, current_name: str, on_rename=None, **kwargs):
        self._input = StyledTextInput(
            text=current_name,
            auto_translate=False,
            multiline=False,
            size_hint=(1, None),
            height=dp(40),
        )
        content = StyledBoxLayout(orientation='vertical', style='', size_x='fill', size_y='auto')
        content.add_widget(self._input)

        kwargs.setdefault('size_x', dp(360))
        super().__init__(
            title='dialog.rename.title',
            content_widget=content,
            actions=[
                {
                    'text': 'dialog.btn.cancel',
                    'style': 'text-button',
                },
                {
                    'text': 'dialog.btn.ok',
                    'style': 'button',
                    'on_release': lambda _dlg: on_rename(self._input.text) if callable(on_rename) else None,
                },
            ],
            **kwargs,
        )
```

---

### Локализация в `StyledPopup`

* Заголовок `title` и подписи кнопок в `actions` переводятся автоматически через `LocalizationMixin`.
* Если заголовок содержит динамические данные (например, имя файла из БД), передайте `auto_translate=False` в `StyledPopup`, но для стандартных кнопок в `actions` укажите `'auto_translate': True`, чтобы кнопки «ОК» и «Отмена» остались переведёнными.
