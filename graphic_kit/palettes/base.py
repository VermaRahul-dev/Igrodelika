"""
PaletteBase — common interface for palette generators.

A palette maps an M3 role name (str) to an RGBA tuple (r, g, b, a) in 0..1.

Concrete implementations:
    PaletteMD    — Material You / HCT via materialyoucolor.
    PaletteFlat  — flat fallback (allow_generate=False).
"""
from __future__ import annotations

from typing import Any


RolePalette = dict[str, tuple[float, float, float, float]]


class PaletteBase:
    """Abstract palette generator. Subclasses implement `generate`."""

    @staticmethod
    def normalize_color(value: Any) -> tuple[float, float, float, float]:
        """'#rgb' / '#rgba' / '#rrggbb' / '#rrggbbaa' / list / tuple -> RGBA floats 0..1."""
        if isinstance(value, str):
            h = value.lstrip('#')
            if len(h) in (3, 4):
                h = ''.join(c * 2 for c in h)
            if len(h) == 6:
                h += 'ff'
            if len(h) != 8:
                raise ValueError(f"Invalid hex color: {value!r}")
            return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4, 6))
        if isinstance(value, (list, tuple)):
            if len(value) == 3:
                return (float(value), float(value), float(value), 1.0)
            if len(value) == 4:
                return tuple(float(v) for v in value)
        raise ValueError(f"Unsupported color format: {value!r}")

    @staticmethod
    def resolve_named_color(name: str) -> str | None:
        """
        Resolve a named CSS color string to '#rrggbb'.

        Uses kivy.utils.hex_colormap (147 CSS3/SVG colors).
        Examples: 'brown' -> '#a52a2a', 'olive' -> '#808000', 'red' -> '#ff0000'.
        """
        if not isinstance(name, str):
            return None
        try:
            from kivy.utils import hex_colormap
            return hex_colormap.get(name.strip().lower())
        except ImportError:
            return None

    @classmethod
    def resolve_seed(cls, seed: Any) -> Any:
        """If `seed` is a named CSS color, return its '#rrggbb' hex; otherwise return as-is."""
        if isinstance(seed, str) and not seed.lstrip().startswith('#'):
            resolved = cls.resolve_named_color(seed)
            if resolved is not None:
                return resolved
        return seed

    @classmethod
    def generate(
        cls,
        seed: Any,
        mode: str = 'light',
        custom_palette: dict[str, Any] | None = None,
        allow_generate: bool = True,
        scheme: str = 'tonal_spot',
    ) -> RolePalette:
        """
        Build a full role palette.

        seed: '#rrggbb' / '#rgb' / (r, g, b) / (r, g, b, a) — base color,
              or a named CSS color string ('brown', 'red', ...) resolved
              via kivy.utils.hex_colormap.
        mode: 'light' | 'dark'.
        custom_palette: role -> color overrides (hex / list / tuple).
        allow_generate: if False, missing roles fall back to base colors
                        (see PaletteFlat).
        scheme: generator-specific scheme name (PaletteMD only).
        """
        raise NotImplementedError


# """
# PaletteBase — common interface for palette generators.

# A palette maps an M3 role name (str) to an RGBA tuple (r, g, b, a) in 0..1.

# Concrete implementations:
#     PaletteMD    — Material You / HCT via materialyoucolor.
#     PaletteFlat  — flat fallback (allow_generate=False).
# """
# from __future__ import annotations

# from typing import Any


# RolePalette = dict[str, tuple[float, float, float, float]]


# class PaletteBase:
#     """Abstract palette generator. Subclasses implement `generate`."""

#     @classmethod
#     def generate(
#         cls,
#         seed: Any,
#         mode: str = 'light',
#         custom_palette: dict[str, Any] | None = None,
#         allow_generate: bool = True,
#         scheme: str = 'tonal_spot',
#     ) -> RolePalette:
#         """
#         Build a full role palette.

#         seed: '#rrggbb' / '#rgb' / (r, g, b) / (r, g, b, a) — base color,
#               or a named CSS color string ('brown', 'red', ...) resolved
#               via kivy.utils.hex_colormap.
#         mode: 'light' | 'dark'.
#         custom_palette: role -> color overrides (hex / list / tuple).
#         allow_generate: if False, missing roles fall back to base colors
#                         (see PaletteFlat).
#         scheme: generator-specific scheme name (PaletteMD only).
#         """
#         raise NotImplementedError