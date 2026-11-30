"""
PaletteFlat — flat palette (allow_generate=False).

Provided colors are used as-is. Missing roles equal their base color.
Named seed strings are resolved via PaletteBase.resolve_seed() (kivy.utils.hex_colormap).
"""
from __future__ import annotations

from typing import Any

from .base import PaletteBase, RolePalette


def _contrast(color: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    r, g, b = color[:3]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    return (0.0, 0.0, 0.0, 1.0) if lum > 0.5 else (1.0, 1.0, 1.0, 1.0)


class PaletteFlat(PaletteBase):
    """Flat palette: missing roles fall back to base colors."""

    @classmethod
    def generate(
        cls,
        seed: Any,
        mode: str = 'light',
        custom_palette: dict[str, Any] | None = None,
        allow_generate: bool = True,
        scheme: str = 'tonal_spot',
    ) -> RolePalette:
        seed = cls.resolve_seed(seed)

        custom = {k: cls.normalize_color(v) for k, v in (custom_palette or {}).items()}

        primary = custom.get('primary') or cls.normalize_color(seed)
        on_primary = custom.get('on_primary') or _contrast(primary)
        surface = custom.get('surface') or primary
        on_surface = custom.get('on_surface') or _contrast(surface)
        secondary = custom.get('secondary') or primary
        on_secondary = custom.get('on_secondary') or _contrast(secondary)
        error = custom.get('error') or primary
        on_error = custom.get('on_error') or _contrast(error)

        built = {
            'primary':                primary,
            'on_primary':             on_primary,
            'primary_container':      custom.get('primary_container') or primary,
            'on_primary_container':   custom.get('on_primary_container') or on_primary,
            'secondary':              secondary,
            'on_secondary':           on_secondary,
            'secondary_container':    custom.get('secondary_container') or secondary,
            'on_secondary_container': custom.get('on_secondary_container') or on_secondary,
            'error':                  error,
            'on_error':               on_error,
            'error_container':        custom.get('error_container') or error,
            'on_error_container':     custom.get('on_error_container') or on_error,
            'surface':                surface,
            'on_surface':             on_surface,
            'surface_variant':        custom.get('surface_variant') or surface,
            'on_surface_variant':     custom.get('on_surface_variant') or on_surface,
            'outline':                custom.get('outline') or surface,
            'outline_variant':        custom.get('outline_variant') or surface,
            'background':             custom.get('background') or surface,
            'on_background':          custom.get('on_background') or on_surface,
        }

        for role, color in custom.items():
            built[role] = color

        return built
