from __future__ import annotations

from abc import ABC, abstractmethod
from graphic_kit.textures.texture import Texture


class GlyphBackend(ABC):
    """Abstract provider for rendering font glyphs and icons into textures."""

    DEFAULT_FALLBACK_ICON = 'help-circle-outline'

    @abstractmethod
    def render_glyph(
        self,
        icon_name: str,
        px_size: int,
        fallback: str | None = DEFAULT_FALLBACK_ICON,
    ) -> Texture | None:
        """Render a font icon or single-character glyph into an abstract Texture.

        If `icon_name` is unknown and `fallback` is provided, renders the
        fallback icon instead.
        """
        pass

    @abstractmethod
    def ensure_font(self) -> bool:
        """Ensure the icon font is registered and ready for rendering."""
        pass
