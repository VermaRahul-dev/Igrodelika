"""
StyledWidget — bare themed widget for building new Styled* from scratch.

Has style properties (background, border, elevation, state colours, ...)
and the shared _redraw/_draw_* pipeline, but no layout and no children
management. Draws its background on pos/size changes.

User kwargs are tracked as overrides and survive theme/style changes.
"""
from kivy.clock import Clock
from kivy.factory import Factory
from kivy.uix.widget import Widget

from ..mixins.auto_size_mixin import AutoSizeMixin
from ..mixins.styled_widget_mixin import StyledWidgetMixin


class StyledWidget(StyledWidgetMixin, AutoSizeMixin, Widget):
    """Bare themed widget — for building new Styled* from scratch."""

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        kwargs.setdefault('style', '')          # no default style
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        super().__init__(**kwargs)

        # background is drawn on pos/size
        self.bind(pos=self._redraw, size=self._redraw)

        self._init_style(theme, explicit)

        # first draw on next frame (canvas may still be empty)
        Clock.schedule_once(self._redraw, 0)


Factory.register('StyledWidget', cls=StyledWidget)