# ui/widgets/styled_progress_bar.py
"""
StyledProgressBar — Material 3 linear progress indicator built on StyledWidgetMixin.
Supports determinate (`value` / `max_value`) and animated `indeterminate` modes.
"""
from __future__ import annotations

from kivy.clock import Clock
from kivy.factory import Factory
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ColorProperty, NumericProperty
from kivy.uix.widget import Widget

from ..mixins.styled_widget_mixin import StyledWidgetMixin


class StyledProgressBar(StyledWidgetMixin, Widget):
    """Material 3 linear progress bar."""

    value = NumericProperty(0.0)
    max_value = NumericProperty(100.0)
    indeterminate = BooleanProperty(False)
    track_height = NumericProperty(0)

    active_color = ColorProperty(None, allownone=True)
    track_color = ColorProperty(None, allownone=True)

    _indet_phase = NumericProperty(0.0)

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        kwargs.setdefault('style', '')
        kwargs.setdefault('size_hint_x', 1)
        kwargs.setdefault('size_hint_y', None)
        kwargs.setdefault('track_height', dp(4))
        kwargs.setdefault('height', kwargs['track_height'])

        super().__init__(**kwargs)
        self._anim_ev = None

        self.bind(
            value=self._redraw_bar,
            max_value=self._redraw_bar,
            track_height=self._on_track_height,
            active_color=self._redraw_bar,
            track_color=self._redraw_bar,
            disabled=self._redraw_bar,
            indeterminate=self._on_indeterminate_changed,
            _indet_phase=self._redraw_bar,
        )

        self._init_style(theme, explicit)
        self.height = self.track_height
        if self.indeterminate:
            self._start_indeterminate()
        self._redraw_bar()

    def _on_track_height(self, instance, val):
        self.height = val
        self._redraw_bar()

    def _on_indeterminate_changed(self, instance, is_indet: bool):
        if is_indet:
            self._start_indeterminate()
        else:
            self._stop_indeterminate()
        self._redraw_bar()

    def _start_indeterminate(self):
        if self._anim_ev is None:
            self._anim_ev = Clock.schedule_interval(self._tick_indeterminate, 1 / 60.0)

    def _stop_indeterminate(self):
        if self._anim_ev is not None:
            self._anim_ev.cancel()
            self._anim_ev = None
        self._indet_phase = 0.0

    def _tick_indeterminate(self, dt):
        if not self.indeterminate or self.get_root_window() is None:
            return
        self._indet_phase = (self._indet_phase + dt * 0.85) % 1.0

    def _resolve_bar_colors(self):
        palette = self._palette()
        disabled = self._is_disabled()

        primary = tuple(self.active_color or palette.get('primary', (0.4, 0.31, 0.64, 1.0)))
        track = tuple(
            self.track_color
            or palette.get('secondary_container', (0.9, 0.88, 0.94, 1.0))
        )
        on_surface = tuple(palette.get('on_surface', (0.11, 0.11, 0.12, 1.0)))

        if disabled:
            return (
                (*on_surface[:3], 0.38),
                (*on_surface[:3], 0.12),
            )
        return primary, track

    def _draw_extra(self):
        self._redraw_bar()

    def _redraw_bar(self, *a):
        self.canvas.after.clear()
        w, h = self.width, self.track_height
        if w <= 0 or h <= 0:
            return

        x = self.x
        y = self.y + (self.height - h) / 2.0
        radius = [h / 2.0]
        active_col, track_col = self._resolve_bar_colors()

        with self.canvas.after:
            # 1. Фон дорожки
            Color(*track_col)
            RoundedRectangle(pos=(x, y), size=(w, h), radius=radius)

            # 2. Активная полоса
            Color(*active_col)
            if self.indeterminate:
                p = self._indet_phase
                seg_w = w * 0.35
                start_x = x - seg_w + (w + seg_w) * p
                clamped_x = max(x, start_x)
                clamped_r = min(x + w, start_x + seg_w)
                bar_w = max(0.0, clamped_r - clamped_x)
                if bar_w > 0:
                    RoundedRectangle(pos=(clamped_x, y), size=(bar_w, h), radius=radius)
            else:
                ratio = max(0.0, min(1.0, self.value / self.max_value)) if self.max_value > 0 else 0.0
                bar_w = w * ratio
                if bar_w > 0:
                    RoundedRectangle(pos=(x, y), size=(bar_w, h), radius=radius)


Factory.register('StyledProgressBar', cls=StyledProgressBar)
