"""Specialized entity builders for 3D world objects."""

from __future__ import annotations

from typing import Any, Callable

from .door_builder import build_door
from .sky_builder import build_sky

BUILTIN_BUILDERS_3D: dict[str, Callable[..., Any]] = {
    "door": build_door,
    "sky": build_sky,
    "sky_dome": build_sky,
}

__all__ = [
    "BUILTIN_BUILDERS_3D",
    "build_door",
    "build_sky",
]
