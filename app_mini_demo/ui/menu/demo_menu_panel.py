"""
Demo: StyledMenuBar, menus defined in code.

- Horizontal menubar: File / Edit / View / Help.
- Each entry opens a StyledMenu under itself on click.
- Click another entry → closes current, opens new.
- Click the same → closes.
- Click outside / Esc → closes.
- Menus: sections, separators, items with icons, one submenu ('Recent').

Run:
    python sand_menubar.py
"""
from __future__ import annotations

from kivy.app import App
from kivy.metrics import dp
from pathlib import Path

from ui_kit.widgets import (
    StyledBoxLayout,
    StyledButton,
    StyledLabel,
    StyledMenuBar,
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

        # --- menubar ---
        self._menubar = StyledMenuBar()
        self._menubar.on_item_click = self._on_menu_item
        self._build_menus(self._menubar)
        root.add_widget(self._menubar)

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

        self._log('ready — menus defined in code')
        return root

    # ------------------------------------------------------------------ #
    #  Menu data
    # ------------------------------------------------------------------ #

    def _build_menus(self, bar: StyledMenuBar):
        icon_dir = Path('resources/icons/day')
        def ico(name):
            p = icon_dir / name
            return str(p) if p.is_file() else ''

        # File
        bar.add_menu('File', [
            {'text': 'Открыть', 'value': 'open', 'icon': ico('file.png'),
             'shortcut': 'Ctrl+O'},
            {'text': 'Сохранить', 'value': 'save', 'icon': ico('download.png'),
             'shortcut': 'Ctrl+S'},
            {'text': 'Recent', 'has_submenu': True, 'submenu_data': [
                {'kind': 'action', 'text': 'a.txt', 'value': 'doc1'},
                {'kind': 'action', 'text': 'b.jpg', 'value': 'doc2'},
                {'kind': 'action', 'text': 'c.mp3', 'value': 'doc3'},
            ]},
            {'kind': 'separator'},
            {'text': 'Выход', 'value': 'quit', 'style': 'menu-item-danger'},
        ])

        # Edit
        bar.add_menu('Edit', [
            {'text': 'Копировать', 'value': 'copy', 'shortcut': 'Ctrl+C'},
            {'text': 'Вставить', 'value': 'paste', 'shortcut': 'Ctrl+V'},
            {'text': 'Вырезать', 'value': 'cut', 'shortcut': 'Ctrl+X'},
            {'kind': 'separator'},
            {'text': 'Найти', 'value': 'find', 'shortcut': 'Ctrl+F'},
        ])

        # View
        bar.add_menu('View', [
            {'text': 'Увеличить', 'value': 'zoom_in', 'shortcut': 'Ctrl++'},
            {'text': 'Уменьшить', 'value': 'zoom_out', 'shortcut': 'Ctrl+-'},
            {'kind': 'separator'},
            {'text': 'Полный экран', 'value': 'fullscreen', 'shortcut': 'F11'},
        ])

        # Help
        bar.add_menu('Help', [
            {'text': 'Документация', 'value': 'docs'},
            {'text': 'О программе', 'value': 'about'},
        ])

    # ------------------------------------------------------------------ #
    #  Callback
    # ------------------------------------------------------------------ #

    def _on_menu_item(self, item, path, menu):
        self._log(
            f'value={item.value!r} text={item.text!r} path={path!r}'
        )

    # ------------------------------------------------------------------ #
    #  Log
    # ------------------------------------------------------------------ #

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