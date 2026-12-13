"""
Demo: StyledComboBox — rich DB search (icons + secondary_text, 5000 items)
vs compact single-line combo box (plain strings + custom input).

Run:
    python sand_combo_box.py
"""
from __future__ import annotations

from kivy.config import Config
Config.set('input', 'mouse', 'mouse,multitouch_on_demand')

from kivy.app import App
from kivy.metrics import dp

from ui_kit.widgets import (
    StyledBoxLayout,
    StyledComboBox,
    StyledLabel,
    StyledScrollView,
    StyledToolBar,
)


def _generate_mock_users(count: int = 5000) -> list[dict]:
    """Генерирует 5000 записей для проверки скорости StyledRecycleView."""
    first_names = ['Алексей', 'Мария', 'Дмитрий', 'Елена', 'Сергей', 'Анна', 'Иван', 'Ольга']
    last_names = ['Смирнов', 'Иванова', 'Кузнецов', 'Попова', 'Соколов', 'Лебедева', 'Козлов', 'Новикова']
    roles = [
        ('Разработка', 'code-tags'),
        ('Дизайн', 'palette-outline'),
        ('Аналитика', 'chart-line'),
        ('Менеджмент', 'briefcase-outline'),
        ('Безопасность', 'shield-account-outline'),
    ]

    users: list[dict] = []
    for i in range(1, count + 1):
        fn = first_names[i % len(first_names)]
        ln = last_names[(i * 3) % len(last_names)]
        dept, icon_name = roles[i % len(roles)]
        full_name = f'{fn} {ln} #{i}'
        users.append({
            'text': full_name,
            'secondary_text': f'{dept} • user{i}@company.ru',
            'icon': icon_name,
            'value': i,
        })
    return users


class SandComboBoxApp(App):
    def build(self):
        root = StyledBoxLayout(
            orientation='vertical',
            style='panel',
            padding=dp(12),
            spacing=dp(12),
        )

        # --- 1. Тулбар ---
        toolbar = StyledToolBar(tool_action=self._on_toolbar_action)
        toolbar.add_tool(text='Выбрать ID #42', tool_id='pick_42', style='tonal-button')
        toolbar.add_tool(text='Сбросить всё', tool_id='reset', style='outlined-button')
        toolbar.add_tool(text='Очистить лог', tool_id='clear_log', style='text-button')
        root.add_widget(toolbar)

        # --- 2. Панель с двумя StyledComboBox ---
        inspector = StyledBoxLayout(
            orientation='vertical',
            style='panel',
            padding=dp(16),
            spacing=dp(12),
            size_hint_y=None,
            height=dp(140),
        )

        # Вариант А: С иконками и secondary_text (5000 записей из БД)
        row_users = StyledBoxLayout(
            orientation='horizontal',
            style='',
            size_hint_y=None,
            height=dp(44),
            spacing=dp(12),
        )
        lbl_users = StyledLabel(
            text='Сотрудник (5000):',
            size_hint=(None, 1),
            width=dp(180),
            halign='left',
            valign='middle',
        )
        lbl_users.bind(size=lambda w, s: setattr(w, 'text_size', s))
        row_users.add_widget(lbl_users)

        self._user_cb = StyledComboBox(
            hint_text='Имя, отдел или email...',
            icon='account-search-outline',
            size_hint=(None, None),
            width=dp(320),
            height=dp(44),
            item_height=dp(56),          # двухстрочная карточка с иконкой
            show_separators=True,
            separator_inset=dp(48),
            menu_width_mode='field',
            menu_max_height=dp(280),
            items=_generate_mock_users(5000),
            on_select=self._on_user_selected,
        )
        row_users.add_widget(self._user_cb)
        row_users.add_widget(StyledBoxLayout(style=''))
        inspector.add_widget(row_users)

        # Вариант Б: Простой однострочный (без иконок и secondary_text)
        row_tag = StyledBoxLayout(
            orientation='horizontal',
            style='',
            size_hint_y=None,
            height=dp(44),
            spacing=dp(12),
        )
        lbl_tag = StyledLabel(
            text='Категория / тег:',
            size_hint=(None, 1),
            width=dp(180),
            halign='left',
            valign='middle',
        )
        lbl_tag.bind(size=lambda w, s: setattr(w, 'text_size', s))
        row_tag.add_widget(lbl_tag)

        self._tag_cb = StyledComboBox(
            hint_text='Выберите или введите свой...',
            size_hint=(None, None),
            width=dp(320),
            height=dp(44),
            show_separators=True,
            #separator_inset=dp(8),
            item_height=dp(40),          # компактная однострочная высота
            allow_custom_value=True,     # разрешает вводить свои значения + Enter
            menu_width_mode='field',
            menu_max_height=dp(200),
            items=[
                'UI / Интерфейс',
                'База данных',
                'Сетевой слой',
                'Графика и рендер',
                'Аудио и звук',
                'Физика',
                'Оптимизация',
                'Документация',
            ],
            on_select=self._on_tag_selected,
        )
        row_tag.add_widget(self._tag_cb)
        row_tag.add_widget(StyledBoxLayout(style=''))
        inspector.add_widget(row_tag)

        root.add_widget(inspector)

        # --- 3. Лог событий ---
        self._log_box = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_hint=(1, None),
            auto_size_y=True,
            spacing=dp(4),
        )
        scroll = StyledScrollView(style='panel')
        scroll.add_widget(self._log_box)
        root.add_widget(scroll)

        self._log('Демо готово. В первом поле поиск работает сразу по имени, отделу и email (5000 строк).')
        return root

    # ------------------------------------------------------------------ #
    #  Callbacks
    # ------------------------------------------------------------------ #

    def _on_toolbar_action(self, tool_id: str):
        if tool_id == 'pick_42':
            self._user_cb.value = 42
            self._log(f'[toolbar] Выбран сотрудник: {self._user_cb.text!r} (value=42)')
        elif tool_id == 'reset':
            self._user_cb.clear()
            self._tag_cb.clear()
            self._log('[toolbar] Оба поля очищены')
        elif tool_id == 'clear_log':
            self._log_box.clear_widgets()

    def _on_user_selected(self, cb, value, raw_item):
        if value is None:
            self._log('[user] Выбор очищен')
        else:
            self._log(f'[user] Выбрано: ID={value} | {raw_item["text"]} ({raw_item["secondary_text"]})')

    def _on_tag_selected(self, cb, value, raw_item):
        is_custom = raw_item is None and value is not None
        kind = 'свой вариант' if is_custom else 'из списка'
        self._log(f'[tag] Выбрано ({kind}): {value!r}')

    def _log(self, text: str):
        lbl = StyledLabel(
            text=text,
            style='card-body',
            size_hint=(1, None),
            auto_size_y=True,
            halign='left',
            valign='top',
        )
        lbl.bind(width=lambda *_: setattr(lbl, 'text_size', (lbl.width, None)))
        self._log_box.add_widget(lbl, index=len(self._log_box.children))


if __name__ == '__main__':
    SandComboBoxApp().run()
