"""
Demo: StyledMenu with nested submenus, sections, icons.

- 'File' button in toolbar opens the menu under itself.
- Items with submenu open a child menu beside them (right if fits, else left).
- Some items have icons (left), some don't.
- Click an action → on_item_click(item, path, menu), tree closes.
- Click outside / Esc / resize → close whole tree.

Run:
    python sand_menu.py
"""
from __future__ import annotations

from pathlib import Path

from kivy.app import App
from kivy.metrics import dp

from ui_kit.widgets import (
    StyledBoxLayout,
    StyledButton,
    StyledLabel,
    StyledMenu,
    StyledScrollView,
)


class SandApp(App):
    def build(self):
        self._log_lines: list[str] = []

        root = StyledBoxLayout(
            orientation='vertical',
            style='panel',
            padding=dp(12),
            spacing=dp(8),
        )

        # --- toolbar ---
        toolbar = StyledBoxLayout(
            orientation='horizontal',
            size_hint_y=None,
            height=dp(48),
            spacing=dp(8),
            style='toolbar',
        )
        self._file_btn = StyledButton(
            text='File', size_hint=(None, None),
            style='tonal-button', on_release=self._toggle_menu,
        )
        toolbar.add_widget(self._file_btn)
        toolbar.add_widget(StyledButton(
            text='Close', size_hint=(None, None),
            style='outlined-button', on_release=lambda *_: self._menu.close_all(),
        ))
        toolbar.add_widget(StyledButton(
            text='Clear log', size_hint=(None, None),
            style='text-button', on_release=lambda *_: self._clear_log(),
        ))
        root.add_widget(toolbar)

        # --- log ---
        self._log_box = StyledBoxLayout(
            orientation='vertical',
            size_hint=(1, None),
            auto_size_y=True,
            spacing=dp(2),
        )
        log_scroll = StyledScrollView(style='panel')
        log_scroll.add_widget(self._log_box)
        root.add_widget(log_scroll)

        # --- menu ---
        self._menu = StyledMenu()
        self._menu.on_item_click = self._on_menu_item

        # pick icons that exist in the project, if any
        icon_dir = Path('resources/icons/day')
        open_icon = str(icon_dir / 'file.png') if (icon_dir / 'file.png').is_file() else ''
        save_icon = str(icon_dir / 'download.png') if (icon_dir / 'download.png').is_file() else ''
        exit_icon = str(icon_dir / 'world.png') if (icon_dir / 'world.png').is_file() else ''

        self._menu.load({'items': [
            {'kind': 'section', 'text': 'File'},
            {'text': 'Открыть', 'value': 'open', 'icon': open_icon,
             'shortcut': 'Ctrl+O'},
            {'text': 'Сохранить', 'value': 'save', 'icon': save_icon,
             'shortcut': 'Ctrl+S'},
            {'text': 'Recent', 'has_submenu': True, 'submenu_data': [
                {'kind': 'action', 'text': 'a.txt', 'value': 'doc1'},
                {'kind': 'action', 'text': 'b.jpg', 'value': 'doc2'},
                {'kind': 'action', 'text': 'c.mp3', 'value': 'doc3'},
            ]},
            {'kind': 'separator'},
            {'text': 'Выход', 'value': 'quit', 'icon': exit_icon,
             'style': 'menu-item-danger'},

            {'kind': 'section', 'text': 'Edit'},
            {'text': 'Копировать', 'value': 'copy', 'shortcut': 'Ctrl+C'},
            {'text': 'Вставить', 'value': 'paste', 'shortcut': 'Ctrl+V'},

            {'text': 'О программе', 'value': 'about'},
        ]})

        return root

    # ------------------------------------------------------------------ #
    #  Menu
    # ------------------------------------------------------------------ #

    def _toggle_menu(self, *_):
        if self._menu.is_open:
            self._menu.close_all()
        else:
            self._menu.open_at(self._file_btn)

    def _on_menu_item(self, item, path, menu):
        self._log(
            f'on_item_click value={item.value!r} '
            f'text={item.text!r} path={path!r}'
        )

    # ------------------------------------------------------------------ #
    #  Log
    # ------------------------------------------------------------------ #

    def _clear_log(self):
        self._log_box.clear_widgets()
        self._log_lines.clear()

    def _log(self, text: str):
        self._log_lines.append(text)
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
    SandApp().run()