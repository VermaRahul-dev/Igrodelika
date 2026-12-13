"""
StyledSplitter — theme-aware wrapper around Kivy's Splitter.
Replaces Kivy's default grey atlas texture with a clean Material-themed handle.
"""
from __future__ import annotations

from kivy.clock import Clock
from kivy.factory import Factory
from kivy.graphics import Color, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.properties import NumericProperty
from kivy.uix.splitter import Splitter

from ..mixins.styled_widget_mixin import StyledWidgetMixin


class StyledSplitter(StyledWidgetMixin, Splitter):
    """Draggable panel splitter styled with the active Material theme."""

    handle_length = NumericProperty(dp(32))
    handle_thickness = NumericProperty(dp(3))

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        kwargs.setdefault('style', '')
        kwargs.setdefault('strip_size', dp(8))
        kwargs.setdefault('rescale_with_parent', True)

        super().__init__(**kwargs)
        self._init_style(theme, explicit)

        strip = self.strip_cls
        if strip is not None:
            strip.background_normal = ''
            strip.background_down = ''
            strip.background_color = (0, 0, 0, 0)
            strip.bind(
                pos=self._redraw_strip,
                size=self._redraw_strip,
                state=self._redraw_strip,
            )

        self.bind(
            sizable_from=self._redraw_strip,
            handle_length=self._redraw_strip,
            handle_thickness=self._redraw_strip,
        )
        Clock.schedule_once(self._redraw_strip, 0)

    def _apply_content_color(self):
        self._redraw_strip()

    def _redraw_strip(self, *args):
        strip = getattr(self, '_strip', None)
        if strip is None:
            return

        palette = self._palette() or {}
        is_active = getattr(strip, 'state', 'normal') == 'down'
        line_col = tuple(palette.get('outline_variant', (0.75, 0.75, 0.78, 1.0)))
        pill_col = tuple(
            palette.get('primary', (0.4, 0.31, 0.64, 1.0))
            if is_active
            else palette.get('on_surface_variant', (0.45, 0.45, 0.5, 0.85))
        )

        vertical_bar = self.sizable_from in ('left', 'right')
        strip.canvas.after.clear()
        with strip.canvas.after:
            Color(*line_col)
            if vertical_bar:
                cx = strip.x + strip.width / 2.0
                Rectangle(pos=(cx - 0.5, strip.y), size=(1, strip.height))
                Color(*pill_col)
                pw, ph = float(self.handle_thickness), min(float(self.handle_length), strip.height * 0.6)
                RoundedRectangle(
                    pos=(strip.x + (strip.width - pw) / 2.0, strip.y + (strip.height - ph) / 2.0),
                    size=(pw, ph),
                    radius=[pw / 2.0],
                )
            else:
                cy = strip.y + strip.height / 2.0
                Rectangle(pos=(strip.x, cy - 0.5), size=(strip.width, 1))
                Color(*pill_col)
                pw, ph = min(float(self.handle_length), strip.width * 0.6), float(self.handle_thickness)
                RoundedRectangle(
                    pos=(strip.x + (strip.width - pw) / 2.0, strip.y + (strip.height - ph) / 2.0),
                    size=(pw, ph),
                    radius=[ph / 2.0],
                )


Factory.register('StyledSplitter', cls=StyledSplitter)
