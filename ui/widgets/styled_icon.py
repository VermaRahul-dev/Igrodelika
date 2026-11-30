from __future__ import annotations

from kivy.factory import Factory
from kivy.properties import ColorProperty, NumericProperty, StringProperty
from kivy.uix.image import Image

from asset_kit.screen_metrics import resolve_metric
from graphics.textures.icon_textures import IconTextures

from ..mixins.asset_mixin import AssetMixin
from ..mixins.styled_widget_mixin import StyledWidgetMixin


def _round_color(col) -> tuple[float, float, float, float]:
    return tuple(round(float(c), 3) for c in col)


class StyledIcon(AssetMixin, StyledWidgetMixin, Image):
    """Unified PNG/JPG, animated icon, & MDI glyph widget with theme/style support."""

    icon_size = NumericProperty(24)
    icon_color = ColorProperty([1, 1, 1, 1])
    role = StringProperty('')

    def __init__(self, source: str = '', theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        self._has_valid_texture = False

        kwargs.setdefault('fallback_asset', IconTextures.DEFAULT_FALLBACK_ICON)
        kwargs.setdefault('style', '')
        kwargs.setdefault('track_hover', False)
        kwargs.setdefault('background_color', (0, 0, 0, 0))
        kwargs.setdefault('hover_color', (0, 0, 0, 0))
        kwargs.setdefault('pressed_color', (0, 0, 0, 0))
        kwargs.setdefault('disabled_bg_color', (0, 0, 0, 0))
        kwargs.setdefault('size_hint', (None, None))
        kwargs.setdefault('fit_mode', 'contain')
        kwargs.setdefault('icon_size', resolve_metric(24, default_unit='dp'))

        explicit = {k: v for k, v in kwargs.items() if k != 'style'}
        super().__init__(source=source, **kwargs)

        self.size = (self.icon_size, self.icon_size)
        self.bind(
            icon_size=self._on_size_changed,
            icon_color=self._apply_content_color,
            theme=self._apply_content_color,
            role=self._apply_content_color,
        )

        self._init_style(theme, explicit)
        self._init_asset_state()

    def _get_preferred_asset_px(self) -> int:
        return max(1, int(round(self.icon_size)))

    def _on_size_changed(self, instance, value) -> None:
        self.size = (value, value)
        if not self.has_active_animation and not self.is_layered:
            self._on_asset_changed()

    def _resolve_color(self) -> tuple[float, float, float, float]:
        if self.role:
            palette = self._palette()
            if self.role in palette:
                return _round_color(palette[self.role])
        return _round_color(self.icon_color)

    def _apply_content_color(self, *a) -> None:
        if not self._has_valid_texture:
            self.color = (1.0, 1.0, 1.0, 0.0)
            return
        self.color = self._resolve_color()

    def _on_asset_texture(self, kivy_tex) -> None:
        self.source = ''
        self.texture = kivy_tex
        self._has_valid_texture = kivy_tex is not None
        self._apply_content_color()

    def _on_asset_hidden(self) -> None:
        self.opacity = 0.0


Factory.register('StyledIcon', cls=StyledIcon)
