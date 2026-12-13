"""
Demo: StyledDropdown + StyledToolBar (short menu vs long scrollable menu).

Run:
    python sand_dropdown.py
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
    StyledScrollView,
    StyledToolBar,
)


def _find_icon(name: str) -> str:
    path = Path('resources/icons/day') / name
    return str(path) if path.is_file() else ''


class SandDropdownApp(App):
    def build(self):
        self._log_lines: list[str] = []

        root = StyledBoxLayout(
            orientation='vertical',
            style='panel',
            padding=dp(12),
            spacing=dp(12),
        )

        # --- 1. Верхний тулбар (StyledToolBar) ---
        toolbar = StyledToolBar(tool_action=self._on_toolbar_action)
        toolbar.add_tool(text='Сбросить', tool_id='reset', style='outlined-button')
        toolbar.add_tool(text='Выбрать Inter', tool_id='set_inter', style='tonal-button')
        toolbar.add_tool(text='Очистить лог', tool_id='clear_log', style='text-button')
        root.add_widget(toolbar)

        # --- 2. Панель свойств (имитация Property Inspector) ---
        inspector = StyledBoxLayout(
            orientation='vertical',
            style='panel',
            padding=dp(16),
            spacing=dp(12),
            size_hint_y=None,
            auto_size_y=True,
        )

        arrow_icon = _find_icon('chevron-down.png') or _find_icon('arrow-down.png')

        # Строка 1: Короткий дропдаун (режим наложения + секции)
        row_blend = StyledBoxLayout(
            orientation='horizontal',
            size_hint_y=None,
            height=dp(56),
            
            spacing=dp(12),
            align_items= "center"
        )
        row_blend.add_widget(StyledLabel(
            text='Режим смешивания:',
            size_hint_x=None,
            width=dp(200),
            halign='left',
            valign='middle',
        ))

        self._blend_dd = StyledDropdown(
            hint_text='Выберите режим...',
            trailing_icon=arrow_icon,
            style='outlined-dropdown',
            size_hint=(None, None),
            width=dp(240),
            height=dp(40),
            auto_size=False,
            menu_width_mode='field',
            value='normal',
            items=[
                {'kind': 'section', 'text': 'Базовые'},
                {'text': 'Normal (Обычный)', 'value': 'normal'},
                {'text': 'Multiply (Умножение)', 'value': 'multiply'},
                {'text': 'Screen (Экран)', 'value': 'screen'},
                {'kind': 'separator'},
                {'kind': 'section', 'text': 'Контраст'},
                {'text': 'Overlay (Перекрытие)', 'value': 'overlay'},
                {'text': 'Soft Light (Мягкий свет)', 'value': 'soft_light'},
            ],
            on_select=self._on_blend_selected,
        )
        row_blend.add_widget(self._blend_dd)
        row_blend.add_widget(StyledBoxLayout())  # распорка справа
        inspector.add_widget(row_blend)

        # Строка 2: Длинный дропдаун с прокруткой (40 шрифтов)
        row_font = StyledBoxLayout(
            orientation='horizontal',
            size_hint_y=None,
            height=dp(56),
            spacing=dp(12),
            align_items= "center"
        )
        row_font.add_widget(StyledLabel(
            text='Семейство шрифта:',
            size_hint_x=None,
            width=dp(200),
            halign='left',
            valign='middle',
        ))

        fonts = [
            'Roboto', 'Inter', 'JetBrains Mono', 'Fira Code', 'Open Sans',
            'Montserrat', 'Lato', 'Poppins', 'Source Sans 3', 'Ubuntu',
            'PT Sans', 'PT Serif', 'Noto Sans', 'Noto Serif', 'Rubik',
            'Nunito', 'Work Sans', 'Manrope', 'IBM Plex Sans', 'IBM Plex Mono',
            'Cascadia Code', 'Consolas', 'Segoe UI', 'Arial', 'Helvetica',
            'Georgia', 'Times New Roman', 'Verdana', 'Tahoma', 'Trebuchet MS',
            'Oswald', 'Raleway', 'Merriweather', 'Playfair Display', 'Lora',
            'Quicksand', 'Comfortaa', 'Exo 2', 'Jost', 'Space Grotesk',
        ]

        self._font_dd = StyledDropdown(
            hint_text='Выберите шрифт (40 шт.)...',
            trailing_icon=arrow_icon,
            style='filled-dropdown',
            size_hint=(None, None),
            width=dp(240),
            height=dp(40),
            auto_size=False,
            menu_width_mode='auto',
            menu_max_height=dp(220),   # <-- включает StyledScrollView в StyledMenu
            items=fonts,
            on_select=self._on_font_selected,
        )
        row_font.add_widget(self._font_dd)
        row_font.add_widget(StyledBoxLayout())  # распорка справа
        inspector.add_widget(row_font)

        root.add_widget(inspector)

        # --- 3. Лог событий ---
        self._log_box = StyledBoxLayout(
            orientation='vertical',
            size_hint=(1, None),
            auto_size_y=True,
            spacing=dp(4),
        )
        scroll = StyledScrollView(style='panel')
        scroll.add_widget(self._log_box)
        root.add_widget(scroll)

        self._log('Демо запущено. Откройте любой список (Esc или клик мимо закрывает меню).')
        return root

    # ------------------------------------------------------------------ #
    #  Callbacks
    # ------------------------------------------------------------------ #

    def _on_toolbar_action(self, tool_id: str):
        if tool_id == 'reset':
            self._blend_dd.value = None
            self._font_dd.value = None
            self._log('[toolbar] Значения обоих дропдаунов сброшены (показывается hint_text)')
        elif tool_id == 'set_inter':
            self._font_dd.value = 'Inter'
            self._log("[toolbar] Программно установлено value='Inter'")
        elif tool_id == 'clear_log':
            self._log_box.clear_widgets()
            self._log_lines.clear()

    def _on_blend_selected(self, dropdown, value, item):
        self._log(f'[blend] Выбрано: text={dropdown.text!r}, value={value!r}')

    def _on_font_selected(self, dropdown, value, item):
        self._log(f'[font] Выбран шрифт: {value!r}')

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
    SandDropdownApp().run()
