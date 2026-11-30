"""
PaletteMD — Material You (HCT) palette via materialyoucolor.

Mirrors KivyMD 2.x (SchemeTonalSpot by default). The `scheme` argument
selects one of the standard Material Color Utilities schemes.

Named seed strings ('brown', 'red', 'olive', ...) are resolved via
PaletteBase.resolve_seed() (kivy.utils.hex_colormap, 147 entries).

Requires: materialyoucolor >= 3.0.4
"""
from __future__ import annotations

from typing import Any

from materialyoucolor.hct import Hct
from materialyoucolor.dynamiccolor.material_dynamic_colors import MaterialDynamicColors

from materialyoucolor.scheme.scheme_tonal_spot import SchemeTonalSpot
from materialyoucolor.scheme.scheme_content import SchemeContent
from materialyoucolor.scheme.scheme_fidelity import SchemeFidelity
from materialyoucolor.scheme.scheme_monochrome import SchemeMonochrome
from materialyoucolor.scheme.scheme_neutral import SchemeNeutral
from materialyoucolor.scheme.scheme_vibrant import SchemeVibrant
from materialyoucolor.scheme.scheme_rainbow import SchemeRainbow
from materialyoucolor.scheme.scheme_expressive import SchemeExpressive
from materialyoucolor.scheme.scheme_fruit_salad import SchemeFruitSalad

from .base import PaletteBase, RolePalette


# ---------------------------------------------------------------------- #
#  Scheme registry
# ---------------------------------------------------------------------- #

_SCHEMES = {
    'tonal_spot':  SchemeTonalSpot,
    'content':     SchemeContent,
    'fidelity':    SchemeFidelity,
    'monochrome':  SchemeMonochrome,
    'neutral':     SchemeNeutral,
    'vibrant':     SchemeVibrant,
    'rainbow':     SchemeRainbow,
    'expressive':  SchemeExpressive,
    'fruit_salad': SchemeFruitSalad,
}


# ---------------------------------------------------------------------- #
#  Helpers
# ---------------------------------------------------------------------- #

def _snake_to_camel(name: str) -> str:
    """on_primary → onPrimary, surface_variant → surfaceVariant."""
    parts = name.split('_')
    return parts[0] + ''.join(p.capitalize() for p in parts[1:])

def _rgba_to_argb(rgba: tuple[float, float, float, float]) -> int:
    r, g, b = rgba[:3]
    r_i = max(0, min(255, int(round(r * 255))))
    g_i = max(0, min(255, int(round(g * 255))))
    b_i = max(0, min(255, int(round(b * 255))))
    return (255 << 24) | (r_i << 16) | (g_i << 8) | b_i


def _argb_to_rgba(argb: int) -> tuple[float, float, float, float]:
    r = (argb >> 16) & 0xFF
    g = (argb >> 8) & 0xFF
    b = argb & 0xFF
    return (r / 255.0, g / 255.0, b / 255.0, 1.0)


# ---------------------------------------------------------------------- #
#  PaletteMD
# ---------------------------------------------------------------------- #

class PaletteMD(PaletteBase):
    """Material You palette generator (HCT via materialyoucolor)."""

    _ROLES = (
        'primary', 'on_primary',
        'primary_container', 'on_primary_container',

        'secondary', 'on_secondary',
        'secondary_container', 'on_secondary_container',

        'tertiary', 'on_tertiary',
        'tertiary_container', 'on_tertiary_container',

        'error', 'on_error',
        'error_container', 'on_error_container',

        # Surface roles (M3)
        'surface', 'on_surface',
        'surface_variant', 'on_surface_variant',
        'surface_dim', 'surface_bright',
        'surface_container_lowest',
        'surface_container_low',
        'surface_container',
        'surface_container_high',
        'surface_container_highest',

        # Inverse & outline
        'inverse_surface', 'inverse_on_surface',
        'inverse_primary',
        'outline', 'outline_variant',

        # Background (legacy)
        'background', 'on_background',
    )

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
        Build an M3 palette using materialyoucolor schemes.

        `scheme` picks the algorithm; unknown names fall back to tonal_spot.
        `allow_generate` is ignored here — PaletteMD always generates.
        Named seed strings are resolved via PaletteBase.resolve_seed().
        """
        seed = cls.resolve_seed(seed)

        is_dark = (mode == 'dark')
        seed_rgba = cls.normalize_color(seed)
        seed_argb = _rgba_to_argb(seed_rgba)
        seed_hct = Hct.from_int(seed_argb)

        scheme_cls = _SCHEMES.get(scheme, SchemeTonalSpot)
        scheme_obj = scheme_cls(seed_hct, is_dark, 0.0)

        palette: RolePalette = {}

        for role in cls._ROLES:
            camel = _snake_to_camel(role)
            dyn = getattr(MaterialDynamicColors, camel, None)
            if dyn is None:
                tone = 40 if not is_dark else 80
                palette[role] = _argb_to_rgba(
                    Hct.from_hct(seed_hct.hue, seed_hct.chroma, tone).to_int()
                )
                continue
            try:
                palette[role] = _argb_to_rgba(dyn.get_argb(scheme_obj))
            except Exception:
                tone = 40 if not is_dark else 80
                palette[role] = _argb_to_rgba(
                    Hct.from_hct(seed_hct.hue, seed_hct.chroma, tone).to_int()
                )

        # Apply user overrides last.
        if custom_palette:
            for role, color in custom_palette.items():
                palette[role] = cls.normalize_color(color)

        return palette


# """
# PaletteMD — Material You (HCT) palette via materialyoucolor.

# Mirrors KivyMD 2.x (SchemeTonalSpot by default). The `scheme` argument
# selects one of the standard Material Color Utilities schemes.

# Named seed strings ('brown', 'red', 'olive', ...) are resolved via
# kivy.utils.hex_colormap (CSS colors, 147 entries). This matches KivyMD 2.x
# behaviour, where `primary_palette = 'Brown'` resolves to CSS `#a52a2a`.

# Requires: materialyoucolor >= 3.0.4
# """
# from __future__ import annotations

# from typing import Any

# from materialyoucolor.hct import Hct
# from materialyoucolor.dynamiccolor.material_dynamic_colors import MaterialDynamicColors

# from materialyoucolor.scheme.scheme_tonal_spot import SchemeTonalSpot
# from materialyoucolor.scheme.scheme_content import SchemeContent
# from materialyoucolor.scheme.scheme_fidelity import SchemeFidelity
# from materialyoucolor.scheme.scheme_monochrome import SchemeMonochrome
# from materialyoucolor.scheme.scheme_neutral import SchemeNeutral
# from materialyoucolor.scheme.scheme_vibrant import SchemeVibrant
# from materialyoucolor.scheme.scheme_rainbow import SchemeRainbow
# from materialyoucolor.scheme.scheme_expressive import SchemeExpressive
# from materialyoucolor.scheme.scheme_fruit_salad import SchemeFruitSalad

# from .base import PaletteBase, RolePalette


# # ---------------------------------------------------------------------- #
# #  Scheme registry
# # ---------------------------------------------------------------------- #

# _SCHEMES = {
#     'tonal_spot':  SchemeTonalSpot,
#     'content':     SchemeContent,
#     'fidelity':    SchemeFidelity,
#     'monochrome':  SchemeMonochrome,
#     'neutral':     SchemeNeutral,
#     'vibrant':     SchemeVibrant,
#     'rainbow':     SchemeRainbow,
#     'expressive':  SchemeExpressive,
#     'fruit_salad': SchemeFruitSalad,
# }


# # ---------------------------------------------------------------------- #
# #  Named color resolution
# # ---------------------------------------------------------------------- #

# def resolve_named_color(name: str) -> str | None:
#     """
#     Resolve a named CSS color string to '#rrggbb'.

#     Uses kivy.utils.hex_colormap (147 CSS3/SVG colors).
#     Examples: 'brown' → '#a52a2a', 'olive' → '#808000', 'red' → '#ff0000'.

#     Returns None if the name is not found.
#     """
#     try:
#         from kivy.utils import hex_colormap
#         return hex_colormap.get(name.lower())
#     except ImportError:
#         return None


# # ---------------------------------------------------------------------- #
# #  Helpers
# # ---------------------------------------------------------------------- #

# def _snake_to_camel(name: str) -> str:
#     """on_primary → onPrimary, surface_variant → surfaceVariant."""
#     parts = name.split('_')
#     return parts[0] + ''.join(p.capitalize() for p in parts[1:])


# def _normalize_color(value: Any) -> tuple[float, float, float, float]:
#     """Hex / list / tuple → RGBA floats 0..1."""
#     if isinstance(value, str):
#         h = value.lstrip('#')
#         if len(h) == 3:
#             h = ''.join(c * 2 for c in h)
#         if len(h) != 6:
#             raise ValueError(f"Invalid hex color: {value!r}")
#         r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
#         return (r, g, b, 1.0)
#     if isinstance(value, (list, tuple)):
#         if len(value) == 3:
#             return (float(value[0]), float(value[1]), float(value[2]), 1.0)
#         if len(value) == 4:
#             return tuple(float(v) for v in value)
#     raise ValueError(f"Unsupported color format: {value!r}")


# def _rgba_to_argb(rgba: tuple[float, float, float, float]) -> int:
#     r, g, b = rgba[:3]
#     r_i = max(0, min(255, int(r * 255)))
#     g_i = max(0, min(255, int(g * 255)))
#     b_i = max(0, min(255, int(b * 255)))
#     return (255 << 24) | (r_i << 16) | (g_i << 8) | b_i


# def _argb_to_rgba(argb: int) -> tuple[float, float, float, float]:
#     r = (argb >> 16) & 0xFF
#     g = (argb >> 8) & 0xFF
#     b = argb & 0xFF
#     return (r / 255.0, g / 255.0, b / 255.0, 1.0)


# # ---------------------------------------------------------------------- #
# #  PaletteMD
# # ---------------------------------------------------------------------- #

# class PaletteMD(PaletteBase):
#     """Material You palette generator (HCT via materialyoucolor)."""

#     _ROLES = (
#         'primary', 'on_primary',
#         'primary_container', 'on_primary_container',

#         'secondary', 'on_secondary',
#         'secondary_container', 'on_secondary_container',

#         'tertiary', 'on_tertiary',
#         'tertiary_container', 'on_tertiary_container',

#         'error', 'on_error',
#         'error_container', 'on_error_container',

#         # Surface roles (M3)
#         'surface', 'on_surface',
#         'surface_variant', 'on_surface_variant',
#         'surface_dim', 'surface_bright',
#         'surface_container_lowest',
#         'surface_container_low',
#         'surface_container',
#         'surface_container_high',
#         'surface_container_highest',

#         # Inverse & outline
#         'inverse_surface', 'inverse_on_surface',
#         'inverse_primary',
#         'outline', 'outline_variant',

#         # Background (legacy)
#         'background', 'on_background',
#     )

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
#         Build an M3 palette using materialyoucolor schemes.

#         `scheme` picks the algorithm; unknown names fall back to tonal_spot.
#         `allow_generate` is ignored here — PaletteMD always generates.
#         Named seed strings are resolved via CSS hex_colormap.
#         """
#         # Resolve named seed if needed.
#         if isinstance(seed, str) and not seed.lstrip().startswith('#'):
#             resolved = resolve_named_color(seed)
#             if resolved is not None:
#                 seed = resolved

#         is_dark = (mode == 'dark')
#         seed_rgba = _normalize_color(seed)
#         seed_argb = _rgba_to_argb(seed_rgba)
#         seed_hct = Hct.from_int(seed_argb)

#         scheme_cls = _SCHEMES.get(scheme, SchemeTonalSpot)
#         scheme_obj = scheme_cls(seed_hct, is_dark, 0.0)

#         palette: RolePalette = {}

#         for role in cls._ROLES:
#             camel = _snake_to_camel(role)
#             dyn = getattr(MaterialDynamicColors, camel, None)
#             if dyn is None:
#                 tone = 40 if not is_dark else 80
#                 palette[role] = _argb_to_rgba(
#                     Hct.from_hct(seed_hct.hue, seed_hct.chroma, tone).to_int()
#                 )
#                 continue
#             try:
#                 palette[role] = _argb_to_rgba(dyn.get_argb(scheme_obj))
#             except Exception:
#                 tone = 40 if not is_dark else 80
#                 palette[role] = _argb_to_rgba(
#                     Hct.from_hct(seed_hct.hue, seed_hct.chroma, tone).to_int()
#                 )

#         # Apply user overrides last.
#         if custom_palette:
#             for role, color in custom_palette.items():
#                 palette[role] = _normalize_color(color)

#         return palette