"""
Демонстрация работы с иконками в StyledList, StyledSection, StyledButton.

Иконки берутся из MDI-шрифта. Кнопка Accent переключает роль цвета
иконок (primary / tertiary / secondary) — тема остаётся light,
меняется только цвет из палитры.
"""
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.metrics import dp

from ui_kit import (
    UI, Theme, StyledList, StyledLabel, StyledButton,
    StyledDivider, StyledBoxLayout,
)


class SandApp(App):
    def build(self):
        UI.apply_theme(Theme(seed='#6750A4', mode='light'))

        self._role_index = 0
        self._roles = ['primary', 'tertiary', 'secondary']

        scroll = ScrollView(size_hint=(1, 1))
        self.root_box = BoxLayout(
            orientation='vertical',
            padding=16,
            spacing=24,
            size_hint=(1, None),
        )
        self.root_box.bind(minimum_height=self.root_box.setter('height'))

        # Кнопка переключения акцентной роли иконок
        self.toggle_btn = StyledButton(
            text=f'Accent: {self._roles[self._role_index]}',
            style='tonal-button',
            size_hint=(1, None),
            height=48,
        )
        self.toggle_btn.bind(on_release=self._toggle_icons)
        self.root_box.add_widget(self.toggle_btn)

        # 1. Список с иконками (файловый менеджер)
        self.root_box.add_widget(StyledLabel(
            text='1. file manager (icons + secondary text)',
            style='title', size_hint_y=None, height=32,
        ))
        self._build_file_list()

        # 2. Секции с иконками
        self.root_box.add_widget(StyledLabel(
            text='2. sections with icons',
            style='title', size_hint_y=None, height=32,
        ))
        self._build_section_list()

        # 3. Кнопки с иконками (разные gravity)
        self.root_box.add_widget(StyledLabel(
            text='3. buttons with icons (gravity)',
            style='title', size_hint_y=None, height=32,
        ))
        self._build_button_row()

        # 4. Яркие карточки с иконками
        self.root_box.add_widget(StyledLabel(
            text='4. list-item-primary with icons',
            style='title', size_hint_y=None, height=32,
        ))
        self._build_bright_list()

        scroll.add_widget(self.root_box)
        return scroll

    # ------------------------------------------------------------------ #
    #  1. Файловый менеджер
    # ------------------------------------------------------------------ #

    def _build_file_list(self):
        self.file_list = StyledList(selection_mode='single', spacing=2)
        items = [
            ('Documents', 'Folder', 'folder', 12),
            ('Downloads', 'Folder', 'download', 8),
            ('Photos', 'Folder', 'camera', 45),
            ('Music', 'Folder', 'music', 120),
            ('Videos', 'Folder', 'movie', 7),
            ('Projects', 'Folder', 'folder', 3),
        ]
        self._file_icons = []
        for text, secondary, icon, value in items:
            item = self.file_list.add_item(
                text,
                secondary_text=secondary,
                icon=icon,
                value=value,
            )
            self._file_icons.append((item, icon))
        self.root_box.add_widget(self.file_list)

    # ------------------------------------------------------------------ #
    #  2. Секции с иконками
    # ------------------------------------------------------------------ #

    def _build_section_list(self):
        self.section_list = StyledList(selection_mode='single', spacing=0)
        self._section_icons = []

        self.section_list.add_section(
            'Images', icon='camera', allow_folding=True,
            icon_size = dp(20)
        )
        for name in ['photo_001.png', 'photo_002.png', 'photo_003.png']:
            item = self.section_list.add_section_item(
                name, icon='file-image-outline',
                secondary_text='image/png',
            )
            self._section_icons.append((item, 'file-image-outline'))

        self.section_list.add_section(
            'Documents', icon='note-text-outline', allow_folding=True,
        )
        for name in ['report.pdf', 'notes.txt']:
            item = self.section_list.add_section_item(
                name, icon='file-document-outline',
                secondary_text='document',
            )
            self._section_icons.append((item, 'file-document-outline'))

        self.root_box.add_widget(self.section_list)

    # ------------------------------------------------------------------ #
    #  3. Кнопки с иконками
    # ------------------------------------------------------------------ #

    def _build_button_row(self):
        row = StyledBoxLayout(
            orientation='horizontal',
            spacing=8,
            size_hint=(1, None),
            height=56,
            # padding = [left, top, right, bottom]
            padding=[dp(16), dp(4), dp(16), dp(4)],
        )
        for gravity in ('left', 'right', 'top', 'bottom', 'center'):
            btn = StyledButton(
                text=gravity.capitalize(),
                icon='cog',
                icon_gravity=gravity,
                icon_size=20,
                style='outlined-button',
                size_hint=(None, 1),
                width=100,
            )
            row.add_widget(btn)
        self.root_box.add_widget(row)

    # ------------------------------------------------------------------ #
    #  4. Яркие карточки
    # ------------------------------------------------------------------ #

    def _build_bright_list(self):
        self.bright_list = StyledList(selection_mode='single', spacing=6)
        items = [
            ('Cloud sync', 'Last: 5 min ago', 'cloud'),
            ('Security', 'All checks passed', 'shield'),
            ('Updates', '2 available', 'download'),
            ('Storage', '45% used', 'server'),
        ]
        self._bright_icons = []
        for text, secondary, icon in items:
            item = self.bright_list.add_item(
                text,
                secondary_text=secondary,
                icon=icon,
                style='list-item-primary',
            )
            self._bright_icons.append((item, icon))
        self.root_box.add_widget(self.bright_list)

    # ------------------------------------------------------------------ #
    #  Переключение акцентной роли иконок
    # ------------------------------------------------------------------ #

    def _toggle_icons(self, *a):
        self._role_index = (self._role_index + 1) % len(self._roles)
        role = self._roles[self._role_index]
        self.toggle_btn.text = f'Accent: {role}'

        # Обновляем роль у всех иконок — цвет берётся из палитры текущей темы
        for view, _ in getattr(self, '_file_icons', []):
            if view._icon_widget:
                view._icon_widget.role = role
        for view, _ in getattr(self, '_section_icons', []):
            if view._icon_widget:
                view._icon_widget.role = role
        for view, _ in getattr(self, '_bright_icons', []):
            if view._icon_widget:
                view._icon_widget.role = role


if __name__ == '__main__':
    SandApp().run()