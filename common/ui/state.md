Обновлённые разделы контекста
Ниже — замены для # Контекст задачи: стилизация UI для pseudo3d_engine. Меняются два блока: «ui/widgets/ — виджеты» и «Ключевые технические решения». Остальное без изменений.

Замена блока «### ui/widgets/ — виджеты»
ui/widgets/ — виджеты
StyledWidget — универсальный миксин с полным набором стилевых свойств, которые могут понадобиться любому нашему виджету: style, color, font_size, bold, background_color, pressed_background_color, border_color, border_width, padding, spacing, tint. Миксин идёт первым в MRO и осознанно затеняет одноимённые свойства Kivy-родителей.

padding / border_width — VariableListProperty (CSS-подобная нотация: 8 → [8,8,8,8], [8,4] → [8,4,8,4] и т.д.). Разворачивание в кортеж из 4 значений делает сам Kivy, и из Python, и из .kv — своего кода не пишем.

border_color — ColorProperty (один цвет на все стороны; разный по сторонам — позже, при потребности).

tint — ColorProperty, задел, реализация позже.

_style_theme — обычный Python-атрибут (не Kivy-Property): виджет помнит свою тему, refresh_all(theme=...) фильтрует по нему. Theme не сериализуем в Kivy-Property без затягивания Kivy в theme.py, поэтому атрибут.

Хуки on_<property> реализуются в каждом Styled* и переносят значение:

в своё поведение (например, _label.bold, _redraw для фона/рамки) — если у родителя такого свойства нет;

в родительское свойство через ParentClass.property.fset(self, value) — если у родителя оно есть (bold/color/font_size/padding у Label, color/font_size/padding/background_color у TextInput).

fset, а не super(): Property — дескриптор, fset — его сырой сеттер, не запускает on_* заново (нет рекурсии) и не зависит от MRO.

Свойство, полностью совпадающее с родительским и не требующее переноса, всё равно объявлено в миксине ради единого набора — цена: один fset в хуке наследника. Дисциплина: каждое затенённое свойство должно иметь on_<property> в наследнике, иначе значение «застрянет» в миксине и не дойдёт до рендера. Проверка — тест, что widget.<prop> = X реально меняет визуал (или явно задокументировано, что no-op).

StyledButton — на ButtonBehavior + StyledWidget + FloatLayout (не Button), потому что Button не контейнер для иконок. Порядок баз: ButtonBehavior первым (даёт state и события нажатия), StyledWidget до FloatLayout (чтобы стилевые Property выиграли в MRO), FloatLayout последним как контейнер.

FloatLayout даёт полный контроль над гравити иконки: left/right/top/bottom/center.

auto_size: если True и size_hint=(None,None) — размер = иконка + текст + spacing + 2*padding (по texture_size).

padding, spacing — в миксине (универсальный набор), у StyledButton используются в _measure/_layout; у StyledLabel/StyledTextInput прокидываются в родителя через fset.

background_color, pressed_background_color, border_color — свойства миксина; у StyledButton фон/рамка рисуются в canvas.before, цвет по state ('normal'/'down' от ButtonBehavior). ButtonBehavior не даёт pressed_background_color — это своё свойство.

color/font_size/bold объявляются в StyledWidget, StyledButton перекладывает в _label через on_color/on_font_size/on_bold (у FloatLayout их нет).

StyledLabel — тонкий: on_color/on_font_size/on_bold/on_padding → Label.<prop>.fset(self, value).

StyledTextInput: color — алиас к foreground_color (через on_color), bold — через font_name, padding/background_color — через TextInput.<prop>.fset.

icon — только файл: StringProperty(''), рендерится Image(source=self.icon, size_hint=(None,None)) внутри FloatLayout. Глиф-иконки не поддерживаем отдельной веткой: глиф — это текст, пользователь кладёт его в text/_label. В коде кнопки нет «глиф vs файл», есть icon (файл) и text (текст, включая глифы).

icon_gravity — 'left'/'right'/'top'/'bottom'/'center', управляет pos_hint/pos картинки в FloatLayout. icon_size — NumericProperty для _measure/_layout.

StyledButton содержит text, icon, icon_gravity, icon_size, auto_size (у FloatLayout их нет); _measure/_layout/_redraw — здесь.

Замена блока «### Ключевые технические решения»
Ключевые технические решения
Универсальный миксин + fset-прокси: StyledWidget объявляет полный набор стилевых свойств и идёт первым в MRO, осознанно затеняя родительские. Перенос значения в родителя — через ParentClass.property.fset(self, value), не через super(). Property — дескриптор, fset — его сырой сеттер, рекурсии нет.

Тип свойства — по родителю: padding/border_width — VariableListProperty (Kivy сам разворачивает 8 / [8,4] / [8,4,2] / [8,4,2,6] в 4 значения, и из Python, и из .kv); border_color/background_color/pressed_background_color/tint — ColorProperty; bold — BooleanProperty; font_size/icon_size/spacing — NumericProperty.

on_<property> не нужно писать, если нет побочного эффекта — Kivy генерирует событие сам. Но при затенении в миксине on_<property> в наследнике обязателен, если значение должно дойти до рендера (см. дисциплину выше).

_style_theme — обычный атрибут, не Kivy-Property: Theme не сериализуем без затягивания Kivy в theme.py. refresh_all(theme=...) фильтрует по getattr(w, '_style_theme', None) is theme.

Импорты: по умолчанию вверху файла; внутри функции — только для разрыва цикла, опциональной зависимости или тяжёлого модуля.

Темы — ресурсы: экран ссылается на имя темы (theme: "dark_purple"), ThemeRegistry резолвит. В будущем — редактор и превью в разных темах (два экземпляра Theme).

Что остаётся в «Что осталось сделать» (актуализировано)
Добавить Theme.shared = Theme(...) в конец theme.py.

Финализировать ui/widgets/styled_widget.py: универсальный набор свойств (style, color, font_size, bold, background_color, pressed_background_color, border_color, border_width(VariableListProperty), padding(VariableListProperty), spacing, tint, _style_theme) + хуки-no-op по умолчанию.

Финализировать ui/widgets/styled_button.py (ButtonBehavior + StyledWidget + FloatLayout; text/icon(файл)/icon_gravity/icon_size/auto_size; _measure + _layout + _redraw; on_color/on_font_size/on_bold → _label).

Финализировать ui/widgets/styled_label.py (тонкий, хуки → Label.<prop>.fset).

Финализировать ui/widgets/styled_text_input.py (on_color → foreground_color, on_bold → font_name, on_padding/on_background_color → TextInput.<prop>.fset).

ui/widgets/__init__.py — экспорт.

Обновить ui/ui.py: фабрики используют Styled*, register_all регистрирует их, эвристика проверяет StyledWidget до Kivy-классов (StyledButton не Button, StyledLabel — наследник Label).

Протестировать цикл: создать кнопку → сменить тему → refresh_all → проверить override; отдельно — что widget.<prop> = X доходит до рендера у каждого Styled*.

Позже: TreeView (общий виджет, не часть ui-editor), IconButton/IconTextButton как отдельные стили или через icon_gravity.

Что меняется в «Открытые вопросы на потом»
bold у StyledButton/StyledTextInput — подмена font_name (какие шрифты в проекте? нужен реестр regular/bold-пар).

border_color — реальная отрисовка рамки (Line в _redraw), сейчас border_width есть, border_color есть, отрисовка — по border_width > 0.

padding у Label/TextInput — затеняем в миксине, проксируем fset; проверить, что внутренний рендер Label/TextInput читает именно затенённое свойство (тест).

tint — задел, реализация позже.

Сохранение вложенных стилей в .txt — нужен dict_to_txt в TextDicLoader или .json.

Outline/tonal для среднего уровня — по вкусу, добавить outlined-button/text-button/danger-button при потребности.

Вторая иконка в кнопке — через icon_right + size_hint_x, если понадобится.

Глиф-иконки — не отдельная ветка: это текст в text/_label; отдельный API не вводим.