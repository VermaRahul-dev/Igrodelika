from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any


@dataclass(frozen=True, slots=True)
class Texture:
    """Platform-agnostic texture handle wrapping a backend-specific native texture."""

    name: str
    width: int
    height: int
    source: str | None = None
    x: int = 0
    y: int = 0
    uv_rect: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)
    native: Any = None

    @property
    def size(self) -> tuple[int, int]:
        return (self.width, self.height)

    def clone(self, **kwargs: Any) -> Texture:
        """Create a lightweight copy with overridden fields."""
        return replace(self, **kwargs)
