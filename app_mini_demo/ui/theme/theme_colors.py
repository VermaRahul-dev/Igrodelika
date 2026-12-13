"""
Demo: render the whole theme palette as rows (background + contrasting text)
with an interactive graphic ColorPicker to test any seed color and Light/Dark mode.

Run:  python sand.py
"""
from kivy.app import App
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.colorpicker import ColorPicker
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView

from ui_kit import UI, Theme, StyledBoxLayout, StyledButton, StyledLabel

# Initial theme settings.
INITIAL_SEED = "#69B8E0"# '#795548'  # Brown
INITIAL_MODE = 'light'


# Pairs of (background role, text role). Covers all M3 pairs.
PAIRS = [
    ('primary', 'on_primary'),
    ('primary_container', 'on_primary_container'),
    ('secondary', 'on_secondary'),
    ('secondary_container', 'on_secondary_container'),
    ('error', 'on_error'),
    ('error_container', 'on_error_container'),
    ('surface', 'on_surface'),
    ('surface', 'on_surface_variant'),
    ('surface_variant', 'on_surface_variant'),
    ('background', 'on_background'),
    ('outline', 'surface'),
    ('outline_variant', 'on_surface'),
]


class SwatchRow(BoxLayout):
    """One row: background color + label with text color."""

    def __init__(self, bg_role, text_role, palette, **kwargs):
        super().__init__(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(48),
            **kwargs,
        )
        self.bg_role = bg_role
        self.text_role = text_role
        self._bg = (0, 0, 0, 1)
        self.bind(pos=self._redraw, size=self._redraw)

        self.lbl = Label(
            text='',
            halign='left',
            valign='middle',
            size_hint=(1, 1),
            padding=(dp(16), 0),
        )
        self.lbl.bind(size=lambda inst, val: setattr(inst, 'text_size', (val[0], None)))
        self.add_widget(self.lbl)

        self.apply_palette(palette)

    def apply_palette(self, palette: dict):
        bg = palette.get(self.bg_role, (1, 0, 1, 1))
        txt = palette.get(self.text_role, (1, 1, 1, 1))
        self._bg = bg
        self.lbl.color = txt
        hex_bg = '#{:02X}{:02X}{:02X}'.format(
            int(round(bg[0] * 255)),
            int(round(bg[1] * 255)),
            int(round(bg[2] * 255)),
        )
        self.lbl.text = f"{self.bg_role}  /  {self.text_role}    ({hex_bg})"
        self._redraw()

    def _redraw(self, *a):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*self._bg)
            Rectangle(pos=self.pos, size=self.size)


class PaletteApp(App):
    def build(self):
        self._seed = INITIAL_SEED
        self._mode = INITIAL_MODE
        self._rows: list[SwatchRow] = []

        theme = Theme(seed=self._seed, mode=self._mode)
        UI.apply_theme(theme)

        root = BoxLayout(orientation='vertical', size_hint=(1, 1))

        # Top bar with current seed info and "Pick Color" button
        top_bar = StyledBoxLayout(
            orientation='horizontal',
            style='panel',
            padding=(dp(16), dp(8)),
            spacing=dp(12),
            size_hint=(1, None),
            height=dp(56),
        )

        self.header_lbl = StyledLabel(
            text=f"Seed: {self._seed}  |  Mode: {self._mode}",
            style='title-medium',
            size_hint=(1, 1),
        )
        top_bar.add_widget(self.header_lbl)

        btn_pick = StyledButton(
            text='Pick Color',
            icon='palette',
            style='button',
            padding=(dp(16), dp(8)),
            size_hint=(None, None),
            auto_size=True,
            pos_hint={'center_y': 0.5},
        )
        btn_pick.bind(on_release=lambda *a: self._open_color_picker())
        top_bar.add_widget(btn_pick)

        root.add_widget(top_bar)

        # Scrollable palette rows
        scroll = ScrollView(size_hint=(1, 1))
        content = BoxLayout(
            orientation='vertical',
            spacing=dp(2),
            size_hint=(1, None),
        )
        content.bind(minimum_height=content.setter('height'))

        palette = theme.palette
        for bg_role, text_role in PAIRS:
            row = SwatchRow(bg_role=bg_role, text_role=text_role, palette=palette)
            self._rows.append(row)
            content.add_widget(row)

        scroll.add_widget(content)
        root.add_widget(scroll)
        return root

    def _open_color_picker(self):
        state = {'seed': self._seed, 'mode': self._mode}

        dialog_body = StyledBoxLayout(
            orientation='vertical',
            style='panel',
            padding=dp(12),
            spacing=dp(10),
        )

        picker = ColorPicker(size_hint=(1, 1))
        try:
            picker.hex_color = self._seed
        except Exception:
            pass

        def _on_picker_color(instance, rgba):
            r, g, b = (int(round(c * 255)) for c in rgba[:3])
            state['seed'] = f'#{r:02X}{g:02X}{b:02X}'

        picker.bind(color=_on_picker_color)
        dialog_body.add_widget(picker)

        controls = BoxLayout(
            orientation='horizontal',
            size_hint_y=None,
            height=dp(44),
            spacing=dp(8),
        )

        btn_light = StyledButton(
            text='Light',
            style='tonal-button' if self._mode == 'light' else 'outlined-button',
            size_hint=(1, 1),
        )
        btn_dark = StyledButton(
            text='Dark',
            style='tonal-button' if self._mode == 'dark' else 'outlined-button',
            size_hint=(1, 1),
        )

        def _set_mode(mode_name):
            state['mode'] = mode_name
            btn_light.style = 'tonal-button' if mode_name == 'light' else 'outlined-button'
            btn_dark.style = 'tonal-button' if mode_name == 'dark' else 'outlined-button'

        btn_light.bind(on_release=lambda *a: _set_mode('light'))
        btn_dark.bind(on_release=lambda *a: _set_mode('dark'))

        popup = Popup(
            title='Choose Seed Color & Theme Mode',
            content=dialog_body,
            size_hint=(0.88, 0.88),
        )

        btn_apply = StyledButton(
            text='Apply',
            style='button',
            size_hint=(1.2, 1),
        )

        def _apply(*a):
            self._apply_new_theme(state['seed'], state['mode'])
            popup.dismiss()

        btn_apply.bind(on_release=_apply)

        controls.add_widget(btn_light)
        controls.add_widget(btn_dark)
        controls.add_widget(btn_apply)
        dialog_body.add_widget(controls)

        popup.open()

    def _apply_new_theme(self, seed: str, mode: str):
        self._seed = seed
        self._mode = mode

        new_theme = Theme(seed=self._seed, mode=self._mode)
        UI.apply_theme(new_theme)

        self.header_lbl.text = f"Seed: {self._seed}  |  Mode: {self._mode}"
        palette = new_theme.palette
        for row in self._rows:
            row.apply_palette(palette)


if __name__ == '__main__':
    PaletteApp().run()

