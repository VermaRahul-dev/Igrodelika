"""
Demo: StyledDropdown adaptive positioning (top/bottom/left/right/center).

Run:
    python sand_dropdown_positions.py
"""
from __future__ import annotations

from kivy.config import Config
Config.set('input', 'mouse', 'mouse,multitouch_on_demand')

from pathlib import Path

from kivy.app import App
from kivy.metrics import dp

from ui_kit.widgets import (
    StyledBoxLayout,
    StyledDropdown,
    StyledLabel,
)


def _find_icon(name: str) -> str:
    path = Path('resources/icons/day') / name
    return str(path) if path.is_file() else ''


class SandDropdownPositionsApp(App):
    def build(self):
        arrow_icon = _find_icon('chevron-down.png') or _find_icon('arrow-down.png')

        root = StyledBoxLayout(
            orientation='vertical',
            style='panel',
            padding=dp(16),
            spacing=dp(12),
        )

        # --- ВЕРХНИЙ РЯД (меню открываются ВНИЗ) ---
        top_row = StyledBoxLayout(
            orientation='horizontal',
            style='',
            size_hint_y=None,
            height=dp(44),
        )
        top_row.add_widget(self._make_dropdown(
            hint='Верх-Лево (вниз)',
            icon=arrow_icon,
            style='outlined-dropdown',
            width_mode='field',
        ))
        top_row.add_widget(StyledBoxLayout(style=''))
        top_row.add_widget(self._make_dropdown(
            hint='Верх-Право (сдвиг влево)',
            icon=arrow_icon,
            style='outlined-dropdown',
            width_mode='fixed',
            fixed_width=dp(300),
        ))
        root.add_widget(top_row)

        # --- ЦЕНТРАЛЬНАЯ ЗОНА (статус + дропдаун со скроллом) ---
        center_box = StyledBoxLayout(
            orientation='vertical',
            style='',
            spacing=dp(12),
        )
        center_box.add_widget(StyledBoxLayout(style=''))

        self._status_lbl = StyledLabel(
            text='Нажмите на любой дропдаун по углам окна, чтобы проверить сторону открытия',
            style='card-body',
            size_hint_y=None,
            height=dp(28),
            halign='center',
            valign='middle',
        )
        self._status_lbl.bind(size=lambda w, s: setattr(w, 'text_size', s))
        center_box.add_widget(self._status_lbl)

        center_row = StyledBoxLayout(
            orientation='horizontal',
            style='',
            size_hint_y=None,
            height=dp(44),
        )
        center_row.add_widget(StyledBoxLayout(style=''))
        center_row.add_widget(self._make_dropdown(
            hint='Центр (длинный список)',
            icon=arrow_icon,
            style='filled-dropdown',
            width_mode='field',
            long_list=True,
        ))
        center_row.add_widget(StyledBoxLayout(style=''))
        center_box.add_widget(center_row)

        center_box.add_widget(StyledBoxLayout(style=''))
        root.add_widget(center_box)

        # --- НИЖНИЙ РЯД (меню переворачиваются ВВЕРХ) ---
        bottom_row = StyledBoxLayout(
            orientation='horizontal',
            style='',
            size_hint_y=None,
            height=dp(44),
        )
        bottom_row.add_widget(self._make_dropdown(
            hint='Низ-Лево (переворот вверх)',
            icon=arrow_icon,
            style='filled-dropdown',
            width_mode='field',
        ))
        bottom_row.add_widget(StyledBoxLayout(style=''))
        bottom_row.add_widget(self._make_dropdown(
            hint='Низ-Право (вверх + влево)',
            icon=arrow_icon,
            style='filled-dropdown',
            width_mode='fixed',
            fixed_width=dp(300),
        ))
        root.add_widget(bottom_row)

        return root

    def _make_dropdown(
        self,
        hint: str,
        icon: str,
        style: str,
        width_mode: str = 'field',
        fixed_width: float = dp(220),
        long_list: bool = False,
    ) -> StyledDropdown:
        if long_list:
            items = [f'Пункт списка №{i}' for i in range(1, 31)]
        else:
            items = [
                {'kind': 'section', 'text': 'Позиция'},
                {'text': 'Вариант 1 — Короткий', 'value': 'v1'},
                {'text': 'Вариант 2 — Средний по длине', 'value': 'v2'},
                {'kind': 'separator'},
                {'text': 'Вариант 3 — Сбросить', 'value': None},
            ]

        dd = StyledDropdown(
            hint_text=hint,
            trailing_icon=icon,
            style=style,
            size_hint=(None, None),
            width=dp(230),
            height=dp(40),
            auto_size=False,
            menu_width_mode=width_mode,
            menu_fixed_width=fixed_width,
            menu_max_height=dp(200),
            items=items,
            on_select=lambda d, val, item: setattr(
                self._status_lbl,
                'text',
                f'[{hint}] → выбрано: {d.text!r} (value={val!r})',
            ),
        )
        return dd


if __name__ == '__main__':
    SandDropdownPositionsApp().run()
