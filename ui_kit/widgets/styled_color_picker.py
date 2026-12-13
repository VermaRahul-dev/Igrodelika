"""
StyledColorPicker & StyledColorDialog — native Material 3 HSV/RGBA color picker
built on StyledSlider, StyledTextInput, StyledPopup, and Procedural HSV Textures.
"""
from __future__ import annotations

import colorsys

from kivy.clock import Clock
from kivy.factory import Factory
from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.graphics.texture import Texture
from kivy.metrics import dp
from kivy.properties import (
    BooleanProperty,
    ColorProperty,
    ListProperty,
    NumericProperty,
    ObjectProperty,
)
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget

from ..mixins.styled_widget_mixin import StyledWidgetMixin
from ..widgets.styled_label import StyledLabel
from ..widgets.styled_slider import StyledSlider
from ..widgets.styled_text_input import StyledTextInput


def rgba_to_hex(rgba: tuple[float, float, float, float], include_alpha: bool = True) -> str:
    r, g, b, a = [max(0, min(255, int(round(c * 255)))) for c in rgba]
    if include_alpha:
        return f'#{r:02X}{g:02X}{b:02X}{a:02X}'
    return f'#{r:02X}{g:02X}{b:02X}'


def hex_to_rgba(text: str) -> tuple[float, float, float, float] | None:
    s = text.strip().lstrip('#')
    if len(s) == 3:
        s = ''.join(ch * 2 for ch in s) + 'FF'
    elif len(s) == 4:
        s = ''.join(ch * 2 for ch in s)
    elif len(s) == 6:
        s = s + 'FF'
    elif len(s) != 8:
        return None
    try:
        r = int(s[0:2], 16) / 255.0
        g = int(s[2:4], 16) / 255.0
        b = int(s[4:6], 16) / 255.0
        a = int(s[6:8], 16) / 255.0
        return (r, g, b, a)
    except ValueError:
        return None


class _SVArea(Widget):
    """2D Saturation (X) x Value (Y) gradient area for a given Hue."""

    hue = NumericProperty(0.75)
    saturation = NumericProperty(0.5)
    value = NumericProperty(0.64)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._tex = Texture.create(size=(64, 64), colorfmt='rgb')
        self._tex.mag_filter = 'linear'
        self._tex.min_filter = 'linear'
        self._grabbed = False
        self._rebuild_texture()

        self.bind(hue=self._on_hue_changed)
        self.bind(pos=self._redraw, size=self._redraw,
                  saturation=self._redraw, value=self._redraw)

    def _on_hue_changed(self, *_args):
        self._rebuild_texture()
        self._redraw()

    def _rebuild_texture(self):
        h = float(self.hue) % 1.0
        buf = bytearray(64 * 64 * 3)
        idx = 0
        for y in range(64):
            v = 1.0 - (y / 63.0)
            for x in range(64):
                s = x / 63.0
                r, g, b = colorsys.hsv_to_rgb(h, s, v)
                buf[idx] = int(r * 255)
                buf[idx + 1] = int(g * 255)
                buf[idx + 2] = int(b * 255)
                idx += 3
        self._tex.blit_buffer(bytes(buf), colorfmt='rgb', bufferfmt='ubyte')

    def _redraw(self, *_args):
        self.canvas.clear()
        if self.width <= 0 or self.height <= 0:
            return
        cx = self.x + float(self.saturation) * self.width
        cy = self.y + float(self.value) * self.height
        r = dp(7)
        with self.canvas:
            Color(1, 1, 1, 1)
            RoundedRectangle(pos=self.pos, size=self.size, texture=self._tex, radius=[dp(8)])
            Color(0, 0, 0, 0.55)
            Line(circle=(cx, cy, r + dp(1)), width=dp(1.5))
            Color(1, 1, 1, 1)
            Line(circle=(cx, cy, r), width=dp(1.8))

    def _update_from_touch(self, touch):
        s = max(0.0, min(1.0, (touch.x - self.x) / max(1.0, self.width)))
        v = max(0.0, min(1.0, (touch.y - self.y) / max(1.0, self.height)))
        self.saturation = s
        self.value = v

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            touch.grab(self)
            self._grabbed = True
            self._update_from_touch(touch)
            return True
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if touch.grab_current is self and self._grabbed:
            self._update_from_touch(touch)
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if touch.grab_current is self and self._grabbed:
            touch.ungrab(self)
            self._grabbed = False
            self._update_from_touch(touch)
            return True
        return super().on_touch_up(touch)


class _HueBar(Widget):
    """Vertical Hue spectrum bar (0.0 .. 1.0)."""

    hue = NumericProperty(0.75)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._tex = Texture.create(size=(1, 64), colorfmt='rgb')
        self._tex.mag_filter = 'linear'
        self._tex.min_filter = 'linear'
        self._grabbed = False

        buf = bytearray(64 * 3)
        for y in range(64):
            r, g, b = colorsys.hsv_to_rgb(1.0 - (y / 63.0), 1.0, 1.0)
            buf[y * 3] = int(r * 255)
            buf[y * 3 + 1] = int(g * 255)
            buf[y * 3 + 2] = int(b * 255)
        self._tex.blit_buffer(bytes(buf), colorfmt='rgb', bufferfmt='ubyte')

        self.bind(pos=self._redraw, size=self._redraw, hue=self._redraw)

    def _redraw(self, *_args):
        self.canvas.clear()
        if self.width <= 0 or self.height <= 0:
            return
        cy = self.y + float(self.hue) * self.height
        with self.canvas:
            Color(1, 1, 1, 1)
            RoundedRectangle(pos=self.pos, size=self.size, texture=self._tex, radius=[dp(8)])
            Color(0, 0, 0, 0.55)
            Line(rounded_rectangle=(self.x - dp(2), cy - dp(4),
                                    self.width + dp(4), dp(8), dp(4)), width=dp(1.5))
            Color(1, 1, 1, 1)
            Line(rounded_rectangle=(self.x - dp(1), cy - dp(3),
                                    self.width + dp(2), dp(6), dp(3)), width=dp(1.8))

    def _update_from_touch(self, touch):
        h = max(0.0, min(1.0, (touch.y - self.y) / max(1.0, self.height)))
        self.hue = h

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            touch.grab(self)
            self._grabbed = True
            self._update_from_touch(touch)
            return True
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if touch.grab_current is self and self._grabbed:
            self._update_from_touch(touch)
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if touch.grab_current is self and self._grabbed:
            touch.ungrab(self)
            self._grabbed = False
            self._update_from_touch(touch)
            return True
        return super().on_touch_up(touch)


class _ColorPreview(Widget):
    """Rounded color swatch preview with checkerboard for alpha."""

    rgba = ColorProperty([0.4, 0.31, 0.64, 1.0])

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(pos=self._redraw, size=self._redraw, rgba=self._redraw)

    def _redraw(self, *_args):
        self.canvas.clear()
        if self.width <= 0 or self.height <= 0:
            return
        r = dp(8)
        with self.canvas:
            Color(0.85, 0.85, 0.88, 1.0)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[r])
            Color(*self.rgba)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[r])
            Color(0.5, 0.5, 0.55, 0.35)
            Line(rounded_rectangle=(self.x, self.y, self.width, self.height, r), width=1)


class _SwatchButton(Widget):
    """Clickable preset color circle."""

    swatch_color = ColorProperty()
    # НЕ on_pick — иначе Kivy воспримет как событие 'pick'
    pick_callback = ObjectProperty(None, allownone=True)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(pos=self._redraw, size=self._redraw, swatch_color=self._redraw)

    def _redraw(self, *_args):
        self.canvas.clear()
        d = min(self.width, self.height)
        if d <= 0:
            return
        x = self.x + (self.width - d) / 2.0
        y = self.y + (self.height - d) / 2.0
        with self.canvas:
            Color(*self.swatch_color)
            Ellipse(pos=(x, y), size=(d, d))
            Color(0.5, 0.5, 0.55, 0.35)
            Line(ellipse=(x, y, d, d), width=1)

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            cb = self.pick_callback
            if callable(cb):
                cb(tuple(self.swatch_color))
            return True
        return super().on_touch_down(touch)


class StyledColorPicker(StyledWidgetMixin, BoxLayout):
    """Native Material 3 HSV/RGBA color picker widget."""

    # Событие Kivy: picker.bind(on_color_change=handler)
    # handler(instance, rgba_tuple)
    __events__ = ('on_color_change',)

    DEFAULT_PRESETS = [
        (0.40, 0.31, 0.64, 1.0),  # Purple
        (0.13, 0.59, 0.95, 1.0),  # Blue
        (0.00, 0.59, 0.53, 1.0),  # Teal
        (0.30, 0.69, 0.31, 1.0),  # Green
        (1.00, 0.76, 0.03, 1.0),  # Amber
        (0.96, 0.26, 0.21, 1.0),  # Red
        (0.91, 0.12, 0.39, 1.0),  # Pink
        (0.26, 0.26, 0.28, 1.0),  # Charcoal
    ]

    color = ColorProperty([0.4, 0.31, 0.64, 1.0])
    show_alpha = BooleanProperty(True)
    presets = ListProperty(DEFAULT_PRESETS)

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        kwargs.setdefault('style', '')
        kwargs.setdefault('orientation', 'vertical')
        kwargs.setdefault('spacing', dp(12))
        kwargs.setdefault('size_hint', (1, None))

        super().__init__(**kwargs)

        self._syncing = False
        r, g, b, a = self.color
        h, s, v = colorsys.rgb_to_hsv(r, g, b)

        # 1. SV square + Hue bar
        top_row = BoxLayout(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(180),
            spacing=dp(12),
        )
        self._sv = _SVArea(hue=h, saturation=s, value=v, size_hint=(1, 1))
        self._hue = _HueBar(hue=h, size_hint=(None, 1), width=dp(24))
        top_row.add_widget(self._sv)
        top_row.add_widget(self._hue)
        self.add_widget(top_row)

        # Слушаем свойства напрямую — надёжнее ObjectProperty-коллбэков.
        self._sv.bind(saturation=self._on_sv_prop, value=self._on_sv_prop)
        self._hue.bind(hue=self._on_hue_prop)

        # 2. Alpha slider row
        self._alpha_row = BoxLayout(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(32) if self.show_alpha else 0,
            spacing=dp(10),
            opacity=1.0 if self.show_alpha else 0.0,
            disabled=not self.show_alpha,
        )
        self._alpha_lbl = StyledLabel(
            text='A:',
            style='label-medium',
            auto_translate=False,
            size_hint=(None, None),
            size=(dp(20), dp(32)),
            halign='left',
            valign='middle',
        )
        self._alpha_slider = StyledSlider(
            min_value=0.0,
            max_value=1.0,
            value=float(a),
            size_hint=(1, None),
            height=dp(32),
        )
        self._alpha_slider.bind(value=self._on_alpha_ui)
        self._alpha_row.add_widget(self._alpha_lbl)
        self._alpha_row.add_widget(self._alpha_slider)
        self.add_widget(self._alpha_row)

        # 3. Preview swatch + HEX input
        hex_row = BoxLayout(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(40),
            spacing=dp(10),
        )
        self._preview = _ColorPreview(
            rgba=list(self.color),
            size_hint=(None, None),
            size=(dp(40), dp(40)),
        )
        self._hex_input = StyledTextInput(
            text=rgba_to_hex(tuple(self.color), include_alpha=self.show_alpha),
            hint_text='#RRGGBBAA',
            auto_translate=False,
            multiline=False,
            size_hint=(1, None),
            height=dp(40),
        )
        self._hex_input.bind(text=self._on_hex_typed)
        hex_row.add_widget(self._preview)
        hex_row.add_widget(self._hex_input)
        self.add_widget(hex_row)

        # 4. Preset swatches
        self._presets_row = BoxLayout(
            orientation='horizontal',
            size_hint=(1, None),
            height=dp(26) if self.presets else 0,
            spacing=dp(8),
            opacity=1.0 if self.presets else 0.0,
        )
        self.add_widget(self._presets_row)
        self._rebuild_presets()

        self._init_style(theme, explicit)
        self.bind(
            color=self._on_external_color,
            show_alpha=self._on_show_alpha,
            presets=self._rebuild_presets,
        )
        self._recompute_height()

    # ------------------------------------------------------------------ #
    #  Событие для внешних подписчиков
    # ------------------------------------------------------------------ #
    def on_color_change(self, rgba):
        """Default handler; переопределяется через bind(on_color_change=...)."""
        pass

    def _emit_color_change(self, rgba):
        self.dispatch('on_color_change', rgba)

    # ------------------------------------------------------------------ #
    #  Layout
    # ------------------------------------------------------------------ #
    def _recompute_height(self, *_args):
        h = dp(180) + dp(40) + self.spacing * 2
        if self.show_alpha:
            h += dp(32) + self.spacing
        if self.presets:
            h += dp(26) + self.spacing
        self.height = h

    def _rebuild_presets(self, *_args):
        self._presets_row.clear_widgets()
        has = bool(self.presets)
        self._presets_row.height = dp(26) if has else 0
        self._presets_row.opacity = 1.0 if has else 0.0
        for col in self.presets:
            rgba = list(col) if len(col) == 4 else [col[0], col[1], col[2], 1.0]
            sw = _SwatchButton(
                swatch_color=rgba,
                pick_callback=self._on_preset_picked,   # ← новое имя
                size_hint=(None, None),
                size=(dp(24), dp(24)),
            )
            self._presets_row.add_widget(sw)
        self._recompute_height()

    def _on_preset_picked(self, rgba):
        col = tuple(rgba) if len(rgba) == 4 else (rgba[0], rgba[1], rgba[2], 1.0)
        self.color = list(col)
        self._emit_color_change(col)
        
    def _on_show_alpha(self, _inst, show: bool):
        self._alpha_row.height = dp(32) if show else 0
        self._alpha_row.opacity = 1.0 if show else 0.0
        self._alpha_row.disabled = not show
        self._sync_ui_from_color()
        self._recompute_height()

    # ------------------------------------------------------------------ #
    #  UI -> color
    # ------------------------------------------------------------------ #
    def _on_sv_prop(self, *_args):
        if not self._syncing:
            self._emit_from_hsv()

    def _on_hue_prop(self, _inst, h):
        if self._syncing:
            return
        self._sv.hue = h
        self._emit_from_hsv()

    def _on_alpha_ui(self, _inst, _val: float):
        if not self._syncing:
            self._emit_from_hsv()

    def _emit_from_hsv(self):
        r, g, b = colorsys.hsv_to_rgb(
            float(self._hue.hue),
            float(self._sv.saturation),
            float(self._sv.value),
        )
        a = float(self._alpha_slider.value) if self.show_alpha else 1.0
        self._syncing = True
        try:
            self.color = [r, g, b, a]
            self._preview.rgba = [r, g, b, a]
            self._hex_input.text = rgba_to_hex((r, g, b, a), include_alpha=self.show_alpha)
        finally:
            self._syncing = False
        self._emit_color_change((r, g, b, a))

    def _on_hex_typed(self, _inst, value: str):
        if self._syncing:
            return
        parsed = hex_to_rgba(value)
        if parsed is None:
            return
        r, g, b, a = parsed
        if not self.show_alpha:
            a = 1.0
        self._syncing = True
        try:
            self.color = [r, g, b, a]
            self._sync_controls_only(r, g, b, a)
        finally:
            self._syncing = False
        self._emit_color_change((r, g, b, a))

    # ------------------------------------------------------------------ #
    #  color -> UI
    # ------------------------------------------------------------------ #
    def _on_external_color(self, _inst, rgba):
        if self._syncing:
            return
        self._sync_ui_from_color()

    def _sync_ui_from_color(self):
        r, g, b, a = self.color
        if not self.show_alpha:
            a = 1.0
        self._syncing = True
        try:
            self._sync_controls_only(r, g, b, a)
            self._hex_input.text = rgba_to_hex((r, g, b, a), include_alpha=self.show_alpha)
        finally:
            self._syncing = False

    def _sync_controls_only(self, r: float, g: float, b: float, a: float):
        h, s, v = colorsys.rgb_to_hsv(r, g, b)
        self._hue.hue = h
        self._sv.hue = h
        self._sv.saturation = s
        self._sv.value = v
        self._alpha_slider.value = a
        self._preview.rgba = [r, g, b, a]