from __future__ import annotations

from kivy.factory import Factory
from kivy.properties import ColorProperty
from kivy.uix.image import Image

from ..mixins.asset_mixin import AssetMixin
from ..mixins.canvas_transform_mixin import CanvasTransformMixin
from ..mixins.styled_widget_mixin import StyledWidgetMixin


class UISprite(CanvasTransformMixin, AssetMixin, Image):
    """Lightweight Kivy sprite widget (static, multi-layer animated, 2D transforms)."""

    color = ColorProperty((1.0, 1.0, 1.0, 0.0))
    tint_color = ColorProperty((1.0, 1.0, 1.0, 1.0))

    def __init__(self, source: str = '', **kwargs):
        kwargs.setdefault('fit_mode', 'contain')
        self._has_valid_texture: bool = False
        super().__init__(source=source, **kwargs)

        self.bind(tint_color=self._sync_tint)
        self._sync_tint()
        self._init_asset_state()

    def _sync_tint(self, *a) -> None:
        if self.is_layered:
            self.color = (1.0, 1.0, 1.0, 0.0)
            self._render_players()
        elif not self._has_valid_texture:
            self.color = (1.0, 1.0, 1.0, 0.0)
        else:
            self.color = tuple(self.tint_color)

    def _on_asset_texture(self, kivy_tex) -> None:
        self._has_valid_texture = kivy_tex is not None
        self.source = ''
        self.texture = kivy_tex
        self._sync_tint()

    def _on_asset_hidden(self) -> None:
        self.opacity = 0.0


class StyledSprite(StyledWidgetMixin, UISprite):
    """Full-featured interactive sprite widget with styling, auto-size, and background support."""

    def __init__(self, source: str = '', **kwargs):
        super().__init__(source=source, **kwargs)
        self.bind(
            selected=self._on_sprite_state_redraw,
            selected_color=self._on_sprite_state_redraw,
            selected_border_color=self._on_sprite_state_redraw,
            border_width=self._on_sprite_state_redraw,
            border_radius=self._on_sprite_state_redraw,
        )

    def _on_sprite_state_redraw(self, *a) -> None:
        redraw = getattr(self, '_redraw', None)
        if callable(redraw):
            redraw()


Factory.register('UISprite', cls=UISprite)
Factory.register('StyledSprite', cls=StyledSprite)

