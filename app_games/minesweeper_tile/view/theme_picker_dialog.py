from __future__ import annotations

from typing import Callable

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.colorpicker import ColorPicker

from ui import StyledBoxLayout, StyledButton
from ui.dialogs.styled_popup import StyledPopup


class ThemePickerDialog:
    """Модальное окно выбора акцента (seed) и режима темы (Light / Dark)."""

    @staticmethod
    def show(
        current_seed: str,
        current_mode: str,
        on_apply: Callable[[str, str], None],
    ) -> None:
        state = {'seed': current_seed, 'mode': current_mode}

        body = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_x='fill',
            size_y=dp(320),
            spacing=dp(10),
        )

        picker = ColorPicker(size_hint=(1, 1))
        try:
            picker.hex_color = current_seed
        except Exception:
            pass

        def _on_color(_instance, rgba) -> None:
            r, g, b = (int(round(c * 255)) for c in rgba[:3])
            state['seed'] = f'#{r:02X}{g:02X}{b:02X}'

        picker.bind(color=_on_color)
        body.add_widget(picker)

        mode_bar = BoxLayout(
            orientation='horizontal',
            size_hint_y=None,
            height=dp(40),
            spacing=dp(8),
        )
        btn_light = StyledButton(
            text='Light',
            auto_translate=False,
            style='tonal-button' if current_mode == 'light' else 'outlined-button',
            size_hint=(1, 1),
        )
        btn_dark = StyledButton(
            text='Dark',
            auto_translate=False,
            style='tonal-button' if current_mode == 'dark' else 'outlined-button',
            size_hint=(1, 1),
        )

        def _set_mode(mode_name: str) -> None:
            state['mode'] = mode_name
            btn_light.style = 'tonal-button' if mode_name == 'light' else 'outlined-button'
            btn_dark.style = 'tonal-button' if mode_name == 'dark' else 'outlined-button'

        btn_light.bind(on_release=lambda *_: _set_mode('light'))
        btn_dark.bind(on_release=lambda *_: _set_mode('dark'))
        mode_bar.add_widget(btn_light)
        mode_bar.add_widget(btn_dark)
        body.add_widget(mode_bar)

        StyledPopup(
            title='theme.title',
            show_close_button=True,
            size_x=dp(460),
            size_y='auto',
            content_widget=body,
            actions=[
                {'text': 'theme.cancel', 'style': 'text-button'},
                {
                    'text': 'theme.apply',
                    'style': 'button',
                    'on_release': lambda _p: on_apply(state['seed'], state['mode']),
                },
            ],
        ).open()
