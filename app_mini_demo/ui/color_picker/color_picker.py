"""
Demo: Opening StyledColorDialog on button click and displaying the chosen color.
Живое обновление превью через on_color_change + фиксация по OK.
"""
from __future__ import annotations

from kivy.app import App
from kivy.metrics import dp

from ui_kit import (
    UI,
    Theme,
    StyledBoxLayout,
    StyledButton,
    StyledLabel,
)
from ui_kit.widgets.styled_color_picker import (
    _ColorPreview,
    rgba_to_hex,
)

from ui_kit.dialogs.styled_color_dialog import StyledColorDialog


class ColorDialogDemoApp(App):
    def build(self):
        self._current_color = (0.40, 0.31, 0.64, 1.0)
        UI.apply_theme(Theme(
            seed=rgba_to_hex(self._current_color, include_alpha=False),
            mode='light',
        ))

        root = StyledBoxLayout(
            orientation='vertical',
            style='panel',
            padding=dp(24),
            spacing=dp(16),
        )

        # --- Строка с превью выбранного цвета и его HEX-кодом ---
        info_row = StyledBoxLayout(
            orientation='horizontal',
            style='',
            size_hint=(1, None),
            height=dp(44),
            spacing=dp(12),
        )
        self._preview = _ColorPreview(
            rgba=list(self._current_color),
            size_hint=(None, None),
            size=(dp(44), dp(44)),
        )
        self._status_lbl = StyledLabel(
            text=f'Selected color: {rgba_to_hex(self._current_color)}',
            style='title-medium',
            auto_translate=False,
            halign='left',
            valign='middle',
        )
        self._status_lbl.bind(
            size=lambda inst, sz: setattr(inst, 'text_size', sz)
        )

        info_row.add_widget(self._preview)
        info_row.add_widget(self._status_lbl)
        root.add_widget(info_row)

        # --- Кнопка открытия диалога выбора цвета ---
        open_btn = StyledButton(
            text='Выбрать цвет...',
            icon='palette',
            style='filled-button',
            auto_translate=False,
            size_hint=(None, None),
            height=dp(44),
            auto_size_x=True,
        )
        open_btn.bind(on_release=self._open_color_dialog)
        root.add_widget(open_btn)

        # --- Распорка вниз ---
        root.add_widget(StyledBoxLayout(style='', size_y='fill'))

        # Ссылка на текущий открытый диалог (чтобы не открыть два)
        self._dlg = None
        return root

    # ------------------------------------------------------------------ #
    #  Диалог
    # ------------------------------------------------------------------ #
    def _open_color_dialog(self, *_args):
        # Не открываем второй диалог поверх первого
        if self._dlg is not None:
            return

        dlg = StyledColorDialog(
            color=self._current_color,
            show_alpha=True,
            title='Выбор цвета',
            auto_translate=False,
            on_select=self._on_color_selected,       # по OK — фиксируем
            on_cancel=self._on_color_cancelled,      # по Cancel — откат превью
            on_color_change=self._on_color_changed,  # живое обновление
        )
        # Запоминаем «исходный» цвет, чтобы откатить при Cancel
        dlg._original_color = self._current_color

        # Как только диалог закрылся — забываем ссылку
        dlg.bind(on_dismiss=lambda *_: setattr(self, '_dlg', None))
        # Если у StyledPopup нет on_dismiss — раскомментируй закрытие в finally
        # в _on_color_selected/_on_color_cancelled ниже.

        self._dlg = dlg
        dlg.open()

    # ------------------------------------------------------------------ #
    #  Коллбэки
    # ------------------------------------------------------------------ #
    def _on_color_changed(self, rgba: tuple[float, float, float, float]):
        """Живое обновление превью и статуса при любом движении в пикере."""
        self._preview.rgba = list(rgba)
        self._status_lbl.text = f'Selected color: {rgba_to_hex(rgba)}'

    def _on_color_selected(self, rgba: tuple[float, float, float, float]):
        """OK — фиксируем новый цвет как текущий."""
        self._current_color = rgba
        self._preview.rgba = list(rgba)
        self._status_lbl.text = f'Selected color: {rgba_to_hex(rgba)}'
        self._dlg = None

    def _on_color_cancelled(self):
        """Cancel — откатываем превью к исходному цвету."""
        self._preview.rgba = list(self._current_color)
        self._status_lbl.text = f'Selected color: {rgba_to_hex(self._current_color)}'
        self._dlg = None


if __name__ == '__main__':
    ColorDialogDemoApp().run()