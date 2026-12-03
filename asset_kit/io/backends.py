from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from ..types.texture import Texture


class TextureBackend(ABC):
    """Abstract driver for loading, slicing, and saving platform textures."""

    @abstractmethod
    def load(self, path: Path, name: str | None = None) -> Texture:
        """Load an image file into a platform-agnostic Texture."""
        raise NotImplementedError

    @abstractmethod
    def save(self, texture: Texture, path: Path) -> Path:
        """Save a Texture (e.g. procedurally generated) to disk."""
        raise NotImplementedError

    @abstractmethod
    def get_sub_region(
        self,
        texture: Texture,
        x: int,
        y: int,
        w: int,
        h: int,
        origin: str = 'top_left',
        name: str | None = None,
    ) -> Texture | None:
        """Slice a sub-region from an existing Texture."""
        raise NotImplementedError


class SoundBackend(ABC):
    """Abstract driver for loading audio assets."""

    @abstractmethod
    def load(self, path: Path, streaming: bool = False) -> Any:
        """Load an audio file into a backend sound object."""
        raise NotImplementedError


class GlyphBackend(ABC):
    """Abstract driver for rendering icon font glyphs (e.g. MDI) into Textures."""

    @abstractmethod
    def render_glyph(self, icon_name: str, px_size: int) -> Texture | None:
        """Render a named glyph at `px_size` pixels into a Texture."""
        raise NotImplementedError

class FontBackend(ABC):
    """Abstract font registration backend."""

    def register(
        self,
        font_name: str,
        path: Path,
        *,
        bold: Path | None = None,
        italic: Path | None = None,
        bold_italic: Path | None = None,
    ) -> None:
        raise NotImplementedError


__all__ = [
    'TextureBackend',
    'SoundBackend',
    'GlyphBackend',
    'FontBackend',
]
