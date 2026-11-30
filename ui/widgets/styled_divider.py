"""
StyledDivider — horizontal or vertical line with insets, thickness,
custom color, and optional image. Theme- and style-aware via StyledWidgetMixin.
"""
from __future__ import annotations

from kivy.factory import Factory
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.properties import (
    ColorProperty,
    NumericProperty,
    OptionProperty,
    StringProperty,
)
from kivy.uix.widget import Widget

from ..mixins.styled_widget_mixin import StyledWidgetMixin


class StyledDivider(StyledWidgetMixin, Widget):
    """Horizontal or vertical divider with insets, thickness, color, image."""

    orientation = OptionProperty('horizontal', options=('horizontal', 'vertical'))
    inset_left = NumericProperty(0)
    inset_right = NumericProperty(0)
    inset_top = NumericProperty(0)
    inset_bottom = NumericProperty(0)

    thickness = NumericProperty(1)
    color = ColorProperty(None, allownone=True)
    image = StringProperty('')

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        kwargs.setdefault('style', '')
        kwargs.setdefault('thickness', dp(1))

        orientation = kwargs.get('orientation', 'horizontal')
        if orientation == 'horizontal':
            if 'size_x' not in kwargs and 'size_hint_x' not in kwargs and 'width' not in kwargs:
                kwargs['size_x'] = 'fill'
            if 'size_y' not in kwargs and 'size_hint_y' not in kwargs and 'height' not in kwargs:
                kwargs['height'] = kwargs['thickness']
                kwargs['size_hint_y'] = None
        else:
            if 'size_x' not in kwargs and 'size_hint_x' not in kwargs and 'width' not in kwargs:
                kwargs['width'] = kwargs['thickness']
                kwargs['size_hint_x'] = None
            if 'size_y' not in kwargs and 'size_hint_y' not in kwargs and 'height' not in kwargs:
                kwargs['size_y'] = 'fill'

        super().__init__(**kwargs)

        self.bind(
            orientation=self._on_orientation_changed,
            inset_left=self._redraw,
            inset_right=self._redraw,
            inset_top=self._redraw,
            inset_bottom=self._redraw,
            thickness=self._on_thickness_changed,
            color=self._redraw,
            image=self._redraw,
        )

        self._init_style(theme, explicit)
        self._on_thickness_changed(self, self.thickness)

    def _on_orientation_changed(self, *a):
        if self.orientation == 'horizontal':
            if self.size_x is None:
                self.size_hint_x = 1
            if self.size_y is None:
                self.size_hint_y = None
                self.height = self.thickness
        else:
            if self.size_x is None:
                self.size_hint_x = None
                self.width = self.thickness
            if self.size_y is None:
                self.size_hint_y = 1
        self._redraw()

    def _on_thickness_changed(self, instance, value):
        if self.orientation == 'horizontal':
            if self.size_y is None:
                self.height = value
        else:
            if self.size_x is None:
                self.width = value
        self._redraw()

    def _resolve_line_color(self):
        if self.color is not None:
            return self.color
        palette = self._palette()
        return palette.get('outline_variant', (0.5, 0.5, 0.5, 1))

    def _calc_line_rect(self) -> tuple[float, float, float, float]:
        if self.orientation == 'horizontal':
            x = float(self.x) + float(self.inset_left)
            w = max(0.0, float(self.width) - float(self.inset_left) - float(self.inset_right))
            y = float(self.y) + (float(self.height) - float(self.thickness)) / 2.0
            return x, y, w, float(self.thickness)
        y = float(self.y) + float(self.inset_bottom)
        h = max(0.0, float(self.height) - float(self.inset_bottom) - float(self.inset_top))
        x = float(self.x) + (float(self.width) - float(self.thickness)) / 2.0
        return x, y, float(self.thickness), h

    def _draw_extra(self):
        """Called automatically by StyledWidgetMixin._redraw() inside canvas.before."""
        x, y, w, h = self._calc_line_rect()
        if w <= 0.0 or h <= 0.0:
            return

        if self.image:
            Color(1.0, 1.0, 1.0, 1.0)
            Rectangle(source=self.image, pos=(x, y), size=(w, h))
            return

        Color(*self._resolve_line_color())
        Rectangle(pos=(x, y), size=(w, h))
        Color(1.0, 1.0, 1.0, 1.0)


Factory.register('StyledDivider', cls=StyledDivider)
