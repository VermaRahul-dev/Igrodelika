from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any
from .texture import Texture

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