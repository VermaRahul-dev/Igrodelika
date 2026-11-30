# Локализация и автоперевод виджетов

Все стилизованные виджеты поддерживают автоматический перевод текста (`text`) и плейсхолдеров (`hint_text`) при смене языка приложения через `UIAssetManager`.

---

## 1. Инициализация и переключение языка (`UIAssetManager`)

Язык приложения определяется автоматически по локали ОС при старте, но его можно задать или переключить вручную в любой момент через `UIAssetManager.shared`:

```python
from pathlib import Path
from ui.assets.asset_manager import UIAssetManager

# Инициализация и загрузка словарей (например strings.json / ui.json / ui.txt)
mgr = UIAssetManager.shared or UIAssetManager()
mgr.load_lang('ui')

# Смена языка в рантайме (мгновенно обновляет все видимые виджеты)
mgr.lang = 'en'   # или 'ru', 'de' и т.д.

# Программный перевод строки вне виджетов (для диалогов, заголовков окон и т.п.)
title_text = mgr.tr('popup.win.title')
items_text = mgr.trn('files.selected_count', count=5)
```

---

## 2. Базовый автоперевод (`text` и `hint_text`)

Отдельные свойства для ключей не требуются — передавайте ключ перевода напрямую в `text` или `hint_text`. Если ключ найден в словаре, виджет подставит перевод и автоматически обновит его при смене языка; если ключ не найден — текст останется как есть:

```python
title = StyledLabel(text='menu.settings.title', style='title')
save_btn = StyledButton(text='common.save', style='button')

# Для полей ввода автоматически переводится подсказка (hint_text):
search = StyledTextInput(hint_text='search.placeholder')
```

---

## 3. Отключение автоперевода (`auto_translate=False`)

По умолчанию `auto_translate=True` включён у всех стилизованных виджетов. Для динамических данных из базы данных, API или пользовательского ввода (имена, числа, сообщения чата) отключите автоперевод, чтобы виджет не искал совпадения в словарях и не тратил ресурсы на подписку:

```python
player_name = StyledLabel(text=db_user.nickname, auto_translate=False)
score_label = StyledLabel(text='1250', auto_translate=False)
```

---

## 4. Подстановка переменных (`tr_args`) и множественные формы (`tr_count`)

* `tr_args` — словарь аргументов для форматирования строки перевода.
* `tr_count` — число для выбора правильной множественной формы по правилам CLDR (`1 файл`, `2 файла`, `5 файлов`). Переменная `{count}` передаётся в шаблон автоматически.

```python
# Строка с переменными: "Привет, {name}!"
greeting = StyledLabel(
    text='dashboard.greeting',
    tr_args={'name': 'Алексей'},
)

# Множественная форма: "Выбрано: {count} элементов"
counter = StyledLabel(
    text='files.selected_count',
    tr_count=5,
)
```

---

## 5. Динамическое обновление в рантайме

Исходный ключ сохраняется внутри виджета, поэтому при изменении `tr_args`, `tr_count` или присвоении нового ключа в `text` перевод пересчитывается автоматически:

```python
counter.tr_count = 12
greeting.tr_args = {'name': 'Мария'}
status.text = 'status.ready'
```

> **Оптимизация и отложенный перевод:** если виджет скрыт (`opacity == 0`) или ещё не добавлен на экран (`parent is None`), пересчёт текста и размеров откладывается до момента его появления.

---

## 6. Создание новых кастомных `Styled*` виджетов

Все виджеты на базе `StyledWidgetMixin` наследуют `LocalizationMixin` автоматически. При проектировании новых компонентов соблюдайте 4 правила:

1. **Простые виджеты с `text` / `hint_text`:** если виджет сам наследуется от `Label` / `TextInput` или объявляет свойство `text = StringProperty('')`, дополнительный код не нужен — перевод сработает из коробки.
2. **Внутренние дочерние лейблы:** если текст отрисовывается во внутреннем `StyledLabel` (например, заголовок карточки или вкладки), передавайте ему `auto_translate=self.auto_translate` и привязывайте изменение `self.auto_translate` к дочернему виджету.
3. **Защита пользовательских данных:** для внутренних меток, куда выводятся пути к файлам, данные из БД или ручной ввод пользователя, явно ставьте `auto_translate=False` (либо оборачивайте внутреннее присваивание `self.text` в `self._applying_tr = True`, как в `StyledComboBox`).
4. **Сложные контейнеры и списки (`retranslate_ui`):** если виджет строит пункты из списков словарей (`items`, `tabs`) или имеет нестандартную логику обновления текста, реализуйте метод `retranslate_ui(self) -> None` — миксин автоматически подпишет виджет на смену локали и вызовет этот метод при переключении языка.

```python
class StyledStatCard(StyledWidgetMixin, BoxLayout):
    title = StringProperty('')
    raw_value = StringProperty('')

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Ключ заголовка переводится автоматически
        self._title_lbl = StyledLabel(text=self.title, auto_translate=self.auto_translate)
        # Значение из БД/статистики не переводится
        self._val_lbl = StyledLabel(text=self.raw_value, auto_translate=False)
        self.add_widget(self._title_lbl)
        self.add_widget(self._val_lbl)
```


### Локализация в `StyledList` и `StyledListItem`

* **Основной заголовок (`text`)** и заголовки секций (`StyledSection`) переводятся автоматически через `LocalizationMixin` — достаточно передать ключ словаря в `add_item('menu.open')` или `add_section('menu.file')`. При смене языка (`UIAssetManager.shared.lang = 'en'`) все элементы и высота строк пересчитываются автоматически.
* **Подзаголовок (`secondary_text`)** не участвует в автопереводе и выводится как есть (предназначен для динамических значений: размеров файлов `'2 KB'`, дат, путей или счётчиков). Если для `secondary_text` всё же нужен перевод, передайте в него явный вызов `_('ваш.ключ')`:

```python
from ui.assets.localization_store import _
from ui.widgets.list import StyledList

lst = StyledList()

# 1. Обычный случай: text переводится сам, а secondary_text (размер файла, дата) выводится как есть
lst.add_item(
    text='game.saves.autosave',   # переведётся само -> «Автосохранение»
    secondary_text='14.2 KB',     # останется «14.2 KB»
)

# 2. Если для secondary_text тоже нужен перевод: оборачиваем ключ в _(...)
# (при смене языка в рантайме такое значение нужно обновить вручную)
lst.add_item(
    text='game.settings.language.title',               # переведётся само -> «Язык»
    secondary_text=_('game.settings.language.hint'),   # явный перевод -> «Выберите язык интерфейса»
)
```

* **Отключение автоперевода (`auto_translate=False`)**:
  * Для всего списка сразу (наследуется всеми строками и секциями):
    ```python
    files_list = StyledList(auto_translate=False)
    ```
  * Для отдельного элемента с динамическими данными (имена файлов, ники игроков, данные из БД):
    ```python
    lst.add_item('save_slot_01.dat', secondary_text='14 KB', auto_translate=False)
    ```

