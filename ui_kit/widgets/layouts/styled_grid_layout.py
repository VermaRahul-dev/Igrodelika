"""
StyledGrid — GridLayout with a style-driven background.

Thin wrapper over GridLayout:
- StyledWidgetMixin — style/theme/border/background.
- AutoSizeMixin — optional content-driven sizing (off by default).
- Theme applied before super().__init__ so KV-created children inherit
  it via on_parent at add_widget time.

Usage:
    StyledGrid(cols=2, spacing=8, theme='brown', style='panel')
    # inside a ScrollView:
    StyledGrid(cols=2, size_hint=(1, None), auto_size=True)

Style defaults to '' (no style).
"""
from __future__ import annotations

from kivy.uix.gridlayout import GridLayout

from ...mixins.auto_size_mixin import AutoSizeMixin
from ...mixins.styled_widget_mixin import StyledWidgetMixin


class StyledGridLayout(StyledWidgetMixin, AutoSizeMixin, GridLayout):
    """GridLayout with a style-driven background."""

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        kwargs.setdefault('style', '')
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        if theme is not None:
            theme_obj = self._resolve_theme(theme) if isinstance(theme, str) else theme
            self.apply_style(theme_obj, force=True)

        super().__init__(**kwargs)

        self.theme = theme
        #self.bind(pos=self._redraw, size=self._redraw)

        #self._bind_content()
        self.activate_auto_size()
        self._init_style(theme, explicit)

    def _measure_content(self):
        return self.minimum_size

    def _subscribe_content(self):
        self.bind(minimum_size=self._on_minimum_size)

    def _unsubscribe_content(self):
        self.unbind(minimum_size=self._on_minimum_size)

    def _on_minimum_size(self, *a):
        self._update_size()


from kivy.factory import Factory
Factory.register('StyledGrid', cls=StyledGridLayout)
