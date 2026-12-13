from __future__ import annotations

from kivy.factory import Factory
from kivy.uix.image import Image

from ..mixins.asset_mixin import AssetMixin
from ..mixins.styled_widget_mixin import StyledWidgetMixin


class StyledImage(AssetMixin, StyledWidgetMixin, Image):
    """Themed UI image & animation widget (supports atlas regions, sub-rects, and layers)."""

    def __init__(self, source: str = '', theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        self._internal_color_update = False
        self._base_content_color = None
        self._has_valid_texture = False

        kwargs.setdefault('style', '')
        kwargs.setdefault('fit_mode', 'contain')
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        super().__init__(source=source, **kwargs)

        if 'color' in explicit:
            self._base_content_color = list(self.color)
            self._user_overrides.add('color')

        self._init_style(theme, explicit)
        self._init_asset_state()

    def _apply_content_color(self) -> None:
        self._internal_color_update = True
        try:
            if not self._has_valid_texture:
                self.color = (1.0, 1.0, 1.0, 0.0)
                return
            if self._base_content_color is not None:
                self.color = tuple(self._base_content_color)
                return
            tint = getattr(self, 'tint', None)
            if tint is not None and len(tint) >= 4 and float(tint[3]) > 0.0:
                self.color = (float(tint[0]), float(tint[1]), float(tint[2]), float(tint[3]))
            else:
                self.color = (1.0, 1.0, 1.0, 1.0)
        finally:
            self._internal_color_update = False

    def _on_asset_texture(self, kivy_tex) -> None:
        self.source = ''
        self.texture = kivy_tex
        self._has_valid_texture = kivy_tex is not None
        self._apply_content_color()

    def _on_asset_hidden(self) -> None:
        self.opacity = 0.0


Factory.register('StyledImage', cls=StyledImage)
