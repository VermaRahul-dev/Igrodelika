"""
StyledLabel — thin Label with a style tag.
"""
from kivy.factory import Factory
from kivy.properties import BooleanProperty
from kivy.uix.label import Label

from ..mixins.styled_widget_mixin import StyledWidgetMixin


class StyledLabel(StyledWidgetMixin, Label):
    """Label with style properties; style applied on construction."""

    wrap_text = BooleanProperty(False)

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        self._internal_color_update = False
        self._base_content_color = None
        kwargs.setdefault('style', 'label')
        kwargs.setdefault('auto_size', False)
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        super().__init__(**kwargs)

        if 'color' in explicit:
            self._base_content_color = list(self.color)
            self._user_overrides.add('color')

        self.bind(
            wrap_text=self._sync_wrap_text,
            width=self._sync_wrap_text,
            opacity=self._on_opacity_changed,
        )
        self._init_style(theme, explicit)
        self._apply_content_color()
        self._sync_wrap_text()

    def _on_opacity_changed(self, *_args) -> None:
        self._apply_content_color()

    def _sync_wrap_text(self, *a) -> None:
        if self.wrap_text or (self.auto_size_y and not self.auto_size_x and self.size_hint_x is not None):
            self.text_size = (self.width, None)

    def _apply_content_color(self) -> None:
        c = self._state_content_color()
        if c and len(c) >= 4:
            op = max(0.0, min(1.0, float(self.opacity)))
            self._internal_color_update = True
            try:
                self.color = (c[0], c[1], c[2], c[3] * op)
            finally:
                self._internal_color_update = False


Factory.register('StyledLabel', cls=StyledLabel)
