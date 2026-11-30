"""
StyledSlider — Material 3 continuous/discrete slider built on StyledWidgetMixin.
"""
from __future__ import annotations

from kivy.factory import Factory
from kivy.graphics import Color, Ellipse, RoundedRectangle
from kivy.metrics import dp
from kivy.properties import BooleanProperty, NumericProperty
from kivy.uix.widget import Widget

from ..mixins.styled_widget_mixin import StyledWidgetMixin


class StyledSlider(StyledWidgetMixin, Widget):
    """Material 3 slider with active/inactive tracks, thumb, and press halo."""

    min_value = NumericProperty(0.0)
    max_value = NumericProperty(100.0)
    value = NumericProperty(50.0)
    step = NumericProperty(0.0)

    track_height = NumericProperty(0)
    thumb_radius = NumericProperty(0)
    _dragging = BooleanProperty(False)

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        kwargs.setdefault('style', '')
        if 'size_x' not in kwargs and 'size_hint_x' not in kwargs and 'width' not in kwargs:
            kwargs['size_x'] = 'fill'
        if 'size_y' not in kwargs and 'size_hint_y' not in kwargs and 'height' not in kwargs:
            kwargs['height'] = dp(40)
            kwargs['size_hint_y'] = None
        kwargs.setdefault('track_height', dp(4))
        kwargs.setdefault('thumb_radius', dp(10))

        super().__init__(**kwargs)

        self.bind(
            value=self._redraw_slider,
            min_value=self._redraw_slider,
            max_value=self._redraw_slider,
            track_height=self._redraw_slider,
            thumb_radius=self._redraw_slider,
            disabled=self._redraw_slider,
            _dragging=self._redraw_slider,
        )

        self._init_style(theme, explicit)
        self._redraw_slider()

    @property
    def normalized_value(self) -> float:
        span = self.max_value - self.min_value
        if span <= 0:
            return 0.0
        return max(0.0, min(1.0, (self.value - self.min_value) / span))

    def _set_from_touch_x(self, touch_x: float) -> None:
        pad = self.thumb_radius
        usable_w = max(1.0, self.width - pad * 2)
        ratio = max(0.0, min(1.0, (touch_x - (self.x + pad)) / usable_w))
        raw_val = self.min_value + ratio * (self.max_value - self.min_value)

        if self.step > 0:
            steps = round((raw_val - self.min_value) / self.step)
            raw_val = self.min_value + steps * self.step

        self.value = max(self.min_value, min(self.max_value, raw_val))

    def on_touch_down(self, touch):
        if self._is_disabled() or not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        touch.grab(self)
        self._dragging = True
        self._set_from_touch_x(touch.x)
        return True

    def on_touch_move(self, touch):
        if touch.grab_current is self:
            self._set_from_touch_x(touch.x)
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if touch.grab_current is self:
            touch.ungrab(self)
            self._dragging = False
            return True
        return super().on_touch_up(touch)

    def _draw_after_extra(self) -> None:
        if self.width <= 0 or self.height <= 0:
            return

        palette = self._palette()
        disabled = self._is_disabled()
        primary = tuple(palette.get('primary', (0.4, 0.31, 0.64, 1.0)))
        on_surface = tuple(palette.get('on_surface', (0.11, 0.11, 0.12, 1.0)))
        track_bg = tuple(
            palette.get('surface_container_highest')
            or palette.get('surface_variant')
            or (*on_surface[:3], 0.24)
        )

        if disabled:
            active_col = (*on_surface[:3], 0.38)
            inactive_col = (*on_surface[:3], 0.12)
            thumb_col = active_col
        else:
            active_col = primary
            inactive_col = track_bg
            thumb_col = primary

        r_thumb = self.thumb_radius
        th = self.track_height
        cy = self.y + self.height / 2.0
        track_x0 = self.x + r_thumb
        track_w = max(0.0, self.width - r_thumb * 2)
        thumb_cx = track_x0 + track_w * self.normalized_value

        # 1. Неактивная дорожка
        Color(*inactive_col)
        RoundedRectangle(
            pos=(track_x0, cy - th / 2.0),
            size=(track_w, th),
            radius=[th / 2.0],
        )

        # 2. Активная дорожка
        active_w = max(0.0, thumb_cx - track_x0)
        if active_w > 0:
            Color(*active_col)
            RoundedRectangle(
                pos=(track_x0, cy - th / 2.0),
                size=(active_w, th),
                radius=[th / 2.0],
            )

        # 3. Ореол при перетаскивании
        if self._dragging and not disabled:
            halo_r = r_thumb * 1.8
            Color(*primary[:3], 0.16)
            Ellipse(
                pos=(thumb_cx - halo_r, cy - halo_r),
                size=(halo_r * 2, halo_r * 2),
            )

        # 4. Бегунок
        Color(*thumb_col)
        Ellipse(
            pos=(thumb_cx - r_thumb, cy - r_thumb),
            size=(r_thumb * 2, r_thumb * 2),
        )
        Color(1.0, 1.0, 1.0, 1.0)

    def _redraw_slider(self, *a):
        self._redraw()


Factory.register('StyledSlider', cls=StyledSlider)
