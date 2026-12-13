"""
Demo: StyledFontDialog with system font folders, family auto-discovery,
AssetManager registration, and live typography preview.
"""
from __future__ import annotations

from pathlib import Path

from kivy.app import App
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout

from asset_kit.manager.asset_manager import AssetManager
from ui_kit import *
from ui_kit.dialogs.styled_font_dialog import StyledFontDialog


LIGHT_THEME = Theme(seed='purple', mode='light', name='font_demo_light')
DARK_THEME = Theme(seed='purple', mode='dark', name='font_demo_dark')


class FontDialogDemoRoot(StyledBoxLayout):
    def __init__(self, **kwargs):
        super().__init__(
            orientation='vertical',
            padding=dp(16),
            spacing=dp(12),
            style='',
            auto_size=False,
            **kwargs,
        )
        self._is_dark = False
        self._assets = AssetManager.default()

        # --- Верхняя панель ---
        top_bar = BoxLayout(orientation='horizontal', size_hint=(1, None), height=dp(40), spacing=dp(8))
        top_bar.add_widget(StyledLabel(
            text='Выбор и предпросмотр шрифта',
            style='title',
            auto_translate=False,
            size_hint=(1, 1),
        ))
        self.theme_btn = StyledButton(
            text='Тёмная тема',
            style='tonal-button',
            auto_translate=False,
            size_hint=(None, 1),
            width=dp(130),
            on_release=self._toggle_theme,
        )
        top_bar.add_widget(self.theme_btn)
        self.add_widget(top_bar)

        # --- Кнопка открытия StyledFontDialog ---
        self.pick_btn = StyledButton(
            text='Выбрать шрифт...',
            icon='format-font',
            style='button',
            auto_translate=False,
            size_hint=(1, None),
            height=dp(44),
            on_release=self._open_font_dialog,
        )
        self.add_widget(self.pick_btn)

        # --- Информация о зарегистрированном шрифте ---
        self.status_lbl = StyledLabel(
            text='Активный шрифт: стандартный (Roboto)',
            style='body-small',
            auto_translate=False,
            size_hint=(1, None),
            height=dp(24),
        )
        self.add_widget(self.status_lbl)

        self.slots_lbl = StyledLabel(
            text='Загруженные начертания: —',
            style='body-small',
            auto_translate=False,
            size_hint=(1, None),
            height=dp(24),
        )
        self.add_widget(self.slots_lbl)

        # --- Карточка живого предпросмотра начертаний ---
        self.preview_card = StyledBoxLayout(
            orientation='vertical',
            size_hint=(1, 1),
            padding=dp(16),
            spacing=dp(10),
            style='card',
            auto_size=False,
        )

        self.sample_regular = StyledLabel(
            text='Regular: Съешь ещё этих мягких французских булок, да выпей чаю. 0123456789',
            style='body',
            auto_translate=False,
            size_hint=(1, None),
            height=dp(44),
        )
        self.sample_bold = StyledLabel(
            text='Bold: The quick brown fox jumps over the lazy dog — Жирное начертание',
            style='body',
            bold=True,
            auto_translate=False,
            size_hint=(1, None),
            height=dp(44),
        )
        self.sample_italic = StyledLabel(
            text='Italic: Курсивное начертание текста для проверки наклона глифов',
            style='body',
            italic=True,
            auto_translate=False,
            size_hint=(1, None),
            height=dp(44),
        )
        self.sample_bold_italic = StyledLabel(
            text='Bold Italic: Полужирный курсив — 1234567890 !@#$%^&*()',
            style='body',
            bold=True,
            italic=True,
            auto_translate=False,
            size_hint=(1, None),
            height=dp(44),
        )

        self._sample_labels = [
            self.sample_regular,
            self.sample_bold,
            self.sample_italic,
            self.sample_bold_italic,
        ]
        for lbl in self._sample_labels:
            self.preview_card.add_widget(lbl)

        self.add_widget(self.preview_card)

    def _toggle_theme(self, *_args):
        self._is_dark = not self._is_dark
        UI.apply_theme(DARK_THEME if self._is_dark else LIGHT_THEME)
        self.theme_btn.text = 'Светлая тема' if self._is_dark else 'Тёмная тема'

    def _open_font_dialog(self, *_args):
        StyledFontDialog.pick_font(
            assets=self._assets,
            on_font_loaded=self._on_font_loaded,
        )

    def _on_font_loaded(self, font_name: str, payload: dict):
        mode = payload.get('mode', 'single')
        self.status_lbl.text = f'Активный шрифт: {font_name} (режим: {mode})'

        loaded_slots = [
            f"{slot}={Path(payload[slot]).name}"
            for slot in ('regular', 'bold', 'italic', 'bold_italic')
            if payload.get(slot) is not None
        ]
        self.slots_lbl.text = 'Файлы: ' + (', '.join(loaded_slots) if loaded_slots else '—')

        # Применяем зарегистрированное имя шрифта ко всем примерам в карточке
        for lbl in self._sample_labels:
            lbl.font_name = font_name


class FontDialogDemoApp(App):
    def build(self):
        Window.size = (800, 600)
        UI.apply_theme(LIGHT_THEME)
        return FontDialogDemoRoot()


if __name__ == '__main__':
    FontDialogDemoApp().run()
