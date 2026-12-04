from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any



@dataclass(frozen=True, slots=True)
class Texture:
    """Platform-agnostic texture handle wrapping a backend-specific native texture."""


    _WRAP_ALIASES = {
        'repeat': 'repeat',
        'clamp': 'clamp_to_edge',
        'clamp_to_edge': 'clamp_to_edge',
        'mirror': 'mirrored_repeat',
        'mirrored': 'mirrored_repeat',
        'mirrored_repeat': 'mirrored_repeat',
    }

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

    @property
    def tex_coords(self) -> tuple[float, ...]:
        """8 UV-координат (u0, v0, u1, v0, u1, v1, u0, v1) из native или uv_rect."""
        if self.native is not None and hasattr(self.native, 'tex_coords'):
            return tuple(self.native.tex_coords)
        u0, v0, u1, v1 = self.uv_rect
        return (u0, v0, u1, v0, u1, v1, u0, v1)

    def set_wrap(self, mode: str = 'repeat') -> None:
        """Устанавливает режим повторения текстуры на бэкенде (если поддерживается)."""
        if self.native is not None and getattr(self.native, 'parent', None) is None:
            if hasattr(self.native, 'wrap'):
                key = str(mode).strip().lower()
                self.native.wrap = self._WRAP_ALIASES.get(key, key)

    def clone(self, **kwargs: Any) -> Texture:
        """Create a lightweight copy with overridden fields."""
        return replace(self, **kwargs)
