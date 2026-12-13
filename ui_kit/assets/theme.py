"""
Theme — an instance of a theme: seed + mode + scheme + spacing/typography/icons
+ contrast + palette + background_images + mode_overrides ('light' / 'dark').

Serialization: to_dict() / from_dict() — full round-trip of all fields.
The palette is built lazily (PaletteMD / PaletteFlat) on first access to
.palette and is invalidated when seed/mode/scheme change.

Dependencies:
    graphics.palettes.*      — palette generation
    ..defaults.spacing       — default scales
    .colors                  — hex <-> rgba helpers for to_dict/from_dict
"""
from __future__ import annotations

from typing import Any

from graphic_kit.palettes.base import PaletteBase, RolePalette
from graphic_kit.palettes.material import PaletteMD
from graphic_kit.palettes.flat import PaletteFlat
from .colors import color_to_hex, normalize_color
from asset_kit.screen_metrics import is_unit_tuple, resolve_metric

from .defaults.spacing import (
    DEFAULT_SPACING,
    DEFAULT_TYPOGRAPHY,
    DEFAULT_ICON_SIZES,
    DEFAULT_CONTRAST,
)

# ---------------------------------------------------------------------- #
#  Defaults
# ---------------------------------------------------------------------- #

DEFAULT_SEED = '#6750A4'
DEFAULT_MODE = 'light'
DEFAULT_SCHEME = 'tonal_spot'


# ---------------------------------------------------------------------- #
#  Theme
# ---------------------------------------------------------------------- #

class Theme:
    """An instance of a theme. Not a singleton — created per preset or from dict."""

    # Process-wide "active" theme; set by UI.apply_theme().
    shared: 'Theme | None' = None

    def __init__(
        self,
        seed: Any = DEFAULT_SEED,
        mode: str = DEFAULT_MODE,
        name: str | None = None,
        spacing: dict[str, int] | None = None,
        typography: dict[str, int] | None = None,
        icon_sizes: dict[str, int] | None = None,
        palette: dict[str, Any] | None = None,
        allow_generate: bool = True,
        scheme: str = DEFAULT_SCHEME,
        contrast: dict[str, float] | None = None,
        background_images: dict[str, dict[str, str]] | None = None,
        mode_overrides: dict[str, dict[str, Any]] | None = None,
    ):
        self.name = name
        self._seed = seed
        self._mode = mode
        self._scheme = scheme

        self._raw_spacing: dict[str, Any] = {**DEFAULT_SPACING, **(spacing or {})}
        self._raw_typography: dict[str, Any] = {**DEFAULT_TYPOGRAPHY, **(typography or {})}
        self._raw_icon_sizes: dict[str, Any] = {**DEFAULT_ICON_SIZES, **(icon_sizes or {})}

        self._spacing: dict[str, float] = self._resolve_scale(DEFAULT_SPACING, spacing, 'dp')
        self._typography: dict[str, float] = self._resolve_scale(DEFAULT_TYPOGRAPHY, typography, 'sp')
        self._icon_sizes: dict[str, float] = self._resolve_scale(DEFAULT_ICON_SIZES, icon_sizes, 'dp')
        self._contrast = {**DEFAULT_CONTRAST, **(contrast or {})}

        self._custom_palette: dict[str, Any] | None = (
            dict(palette) if palette else None
        )
        self._allow_generate = allow_generate
        self._background_images: dict[str, dict[str, str]] = dict(
            background_images or {}
        )
        self._mode_overrides: dict[str, dict[str, Any]] = {
            m: dict(cfg)
            for m, cfg in (mode_overrides or {}).items()
            if m in ('light', 'dark') and isinstance(cfg, dict)
        }

        # Built lazily in .palette; reset when seed/mode/scheme change.
        self._palette: dict[str, tuple[float, float, float, float]] | None = None
        self._on_change_callbacks: list = []

    # ------------------------------------------------------------------ #
    #  seed / mode / scheme — setters invalidate the palette cache
    # ------------------------------------------------------------------ #

    @property
    def seed(self) -> Any:
        """Seed color: hex string, rgb(a) tuple, or CSS color name."""
        return self._seed

    @seed.setter
    def seed(self, value: Any) -> None:
        self._seed = value
        self._palette = None

    @property
    def mode(self) -> str:
        """'light' or 'dark'."""
        return self._mode

    @mode.setter
    def mode(self, value: str) -> None:
        if value not in ('light', 'dark'):
            raise ValueError(f"mode must be 'light' or 'dark', got {value!r}")
        self._mode = value
        self._palette = None

    @property
    def scheme(self) -> str:
        """PaletteMD scheme name (e.g. 'tonal_spot', 'vibrant', ...)."""
        return self._scheme

    @scheme.setter
    def scheme(self, value: str) -> None:
        self._scheme = value
        self._palette = None

    # ------------------------------------------------------------------ #
    #  Scales (spacing / typography / icons / contrast)
    # ------------------------------------------------------------------ #

    @property
    def spacing(self) -> dict[str, float]:
        """Semantic spacing tokens (xs, sm, md, lg, xl, xxl) in pixels."""
        return self._spacing

    @spacing.setter
    def spacing(self, value: dict[str, Any] | None) -> None:
        self._raw_spacing = {**DEFAULT_SPACING, **(value or {})}
        self._spacing = self._resolve_scale(DEFAULT_SPACING, value, 'dp')

    @property
    def typography(self) -> dict[str, float]:
        """M3 typography scale in pixels."""
        return self._typography

    @typography.setter
    def typography(self, value: dict[str, Any] | None) -> None:
        self._raw_typography = {**DEFAULT_TYPOGRAPHY, **(value or {})}
        self._typography = self._resolve_scale(DEFAULT_TYPOGRAPHY, value, 'sp')

    @property
    def icon_sizes(self) -> dict[str, float]:
        """Semantic icon sizes in pixels."""
        return self._icon_sizes

    @icon_sizes.setter
    def icon_sizes(self, value: dict[str, Any] | None) -> None:
        self._raw_icon_sizes = {**DEFAULT_ICON_SIZES, **(value or {})}
        self._icon_sizes = self._resolve_scale(DEFAULT_ICON_SIZES, value, 'dp')

    @property
    def contrast(self) -> dict[str, float]:
        """State-layer alpha values (pressed, hover, focused, ...)."""
        return self._contrast

    @contrast.setter
    def contrast(self, value: dict[str, float]) -> None:
        self._contrast = {**DEFAULT_CONTRAST, **(value or {})}

    # ------------------------------------------------------------------ #
    #  background_images
    # ------------------------------------------------------------------ #

    @property
    def background_images(self) -> dict[str, dict[str, str]]:
        """Role -> {state: path} map used by Style._resolve_image()."""
        return self._background_images

    @background_images.setter
    def background_images(self, value: dict[str, dict[str, str]]) -> None:
        self._background_images = dict(value or {})

    # ------------------------------------------------------------------ #
    #  Palette (lazy) & Mode Switching
    # ------------------------------------------------------------------ #

    @property
    def palette(self) -> dict[str, tuple[float, float, float, float]]:
        """Resolved role -> rgba palette. Built lazily, cached until invalidated."""
        if self._palette is None:
            self._palette = self._build_palette()
        return self._palette

    def _generator(self) -> type[PaletteBase]:
        """Palette generator class: PaletteMD when generating, PaletteFlat otherwise."""
        return PaletteMD if self._allow_generate else PaletteFlat

    def _build_palette(self) -> RolePalette:
        """Build the palette from seed/mode/scheme/custom_palette + mode_overrides."""
        generator = self._generator()
        mode_cfg = self._mode_overrides.get(self._mode) or {}

        effective_seed = mode_cfg.get('seed', self._seed)
        effective_scheme = mode_cfg.get('scheme', self._scheme)

        merged_custom: dict[str, Any] = {}
        if self._custom_palette:
            merged_custom.update(self._custom_palette)
        if isinstance(mode_cfg.get('palette'), dict):
            merged_custom.update(mode_cfg['palette'])

        return generator.generate(
            seed=effective_seed,
            mode=self._mode,
            custom_palette=merged_custom or None,
            allow_generate=self._allow_generate,
            scheme=effective_scheme,
        )

    def with_mode(self, mode: str) -> 'Theme':
        """Return a copy of this theme switched to 'light' or 'dark'."""
        if mode not in ('light', 'dark'):
            raise ValueError(f"mode must be 'light' or 'dark', got {mode!r}")
        data = self.to_dict()
        data['mode'] = mode
        return Theme.from_dict(data, name=self.name)

    def resolve_color(self, value: Any) -> tuple[float, float, float, float]:
        """Resolve a palette role ('primary'), CSS color ('coral'), HEX, or RGB(A)."""
        if isinstance(value, str):
            pal = self.palette
            if value in pal:
                return pal[value]

            css_hex = self._generator().resolve_named_color(value)
            if css_hex is not None:
                return normalize_color(css_hex)

        return normalize_color(value)

    # ------------------------------------------------------------------ #
    #  Serialization
    # ------------------------------------------------------------------ #

    @staticmethod
    def _resolve_scale(
        defaults: dict[str, Any],
        overrides: dict[str, Any] | None,
        default_unit: str,
    ) -> dict[str, float]:
        """Merge defaults with overrides and convert every entry to pixels."""
        merged = {**defaults, **(overrides or {})}
        return {
            k: resolve_metric(v, default_unit=default_unit)
            for k, v in merged.items()
        }

    @staticmethod
    def _serialize_scale(raw_scale: dict[str, Any]) -> dict[str, Any]:
        """Prepare scale for to_dict(): turn (num, unit) tuples back into '20dp' strings."""
        out: dict[str, Any] = {}
        for k, v in raw_scale.items():
            if is_unit_tuple(v):
                num, unit = v
                out[k] = f"{num}{unit}"
            else:
                out[k] = v
        return out

    def to_dict(self) -> dict:
        """Serialize the theme to a plain dict (including 'light' / 'dark' mode overrides)."""
        seed = self._seed
        if isinstance(seed, (tuple, list)):
            seed = color_to_hex(normalize_color(seed))

        data: dict[str, Any] = {
            'name': self.name,
            'seed': seed,
            'mode': self._mode,
            'spacing': self._serialize_scale(self._raw_spacing),
            'typography': self._serialize_scale(self._raw_typography),
            'icon_sizes': self._serialize_scale(self._raw_icon_sizes),
            'contrast': dict(self._contrast),
        }

        if self._custom_palette:
            data['palette'] = {
                role: color_to_hex(normalize_color(color))
                for role, color in self._custom_palette.items()
            }
        if self._background_images:
            data['bg_images'] = {
                role: dict(states)
                for role, states in self._background_images.items()
            }
        if not self._allow_generate:
            data['allow_generate'] = False
        if self._scheme != DEFAULT_SCHEME:
            data['scheme'] = self._scheme

        for m in ('light', 'dark'):
            m_cfg = self._mode_overrides.get(m)
            if m_cfg:
                m_out: dict[str, Any] = {}
                if 'seed' in m_cfg:
                    m_seed = m_cfg['seed']
                    if isinstance(m_seed, (tuple, list)):
                        m_seed = color_to_hex(normalize_color(m_seed))
                    m_out['seed'] = m_seed
                if 'scheme' in m_cfg:
                    m_out['scheme'] = m_cfg['scheme']
                if isinstance(m_cfg.get('palette'), dict) and m_cfg['palette']:
                    m_out['palette'] = {
                        role: color_to_hex(normalize_color(color))
                        for role, color in m_cfg['palette'].items()
                    }
                if m_out:
                    data[m] = m_out

        return data

    @classmethod
    def from_dict(cls, data: dict, name: str | None = None) -> 'Theme':
        """Build a Theme from a plain dict."""
        if not isinstance(data, dict):
            raise ValueError(
                f"Theme.from_dict expects dict, got {type(data).__name__}"
            )
        mode_overrides = {
            m: data[m]
            for m in ('light', 'dark')
            if isinstance(data.get(m), dict)
        }
        return cls(
            seed=data.get('seed', DEFAULT_SEED),
            mode=data.get('mode', DEFAULT_MODE),
            name=name or data.get('name'),
            spacing=data.get('spacing'),
            typography=data.get('typography'),
            icon_sizes=data.get('icon_sizes'),
            palette=data.get('palette'),
            allow_generate=data.get('allow_generate', True),
            scheme=data.get('scheme', DEFAULT_SCHEME),
            contrast=data.get('contrast'),
            background_images=data.get('bg_images'),
            mode_overrides=mode_overrides or None,
        )

    # ------------------------------------------------------------------ #
    #  Repr
    # ------------------------------------------------------------------ #

    def __repr__(self) -> str:
        parts = [
            f"name={self.name!r}",
            f"seed={self._seed!r}",
            f"mode={self._mode!r}",
            f"scheme={self._scheme!r}",
        ]
        if self._custom_palette:
            parts.append('custom_palette')
        if self._mode_overrides:
            parts.append(f"modes({','.join(self._mode_overrides)})")
        if self._contrast != DEFAULT_CONTRAST:
            parts.append('custom_contrast')
        if self._background_images:
            parts.append(f'images({len(self._background_images)} roles)')
        if self._raw_typography != DEFAULT_TYPOGRAPHY:
            parts.append('custom_typography')
        if self._raw_icon_sizes != DEFAULT_ICON_SIZES:
            parts.append('custom_icon_sizes')
        if not self._allow_generate:
            parts.append('flat')
        return f"Theme({', '.join(parts)})"


    #-----------------------------------------------------------------------
    def bind_change(self, callback) -> None:
        """Subscribe a listener called whenever mode/seed/scheme changes."""
        if callback not in self._on_change_callbacks:
            self._on_change_callbacks.append(callback)

    def _notify_change(self) -> None:
        for cb in list(self._on_change_callbacks):
            cb(self)

    def switch_mode(
        self,
        mode: str | bool | None = None,
        is_dark: bool | None = None,
    ) -> 'Theme':
        """Switch between 'light' and 'dark' in-place and notify subscribers."""
        target = is_dark if is_dark is not None else mode
        if target is None:
            new_mode = 'dark' if self._mode == 'light' else 'light'
        elif isinstance(target, bool):
            new_mode = 'dark' if target else 'light'
        elif target in ('light', 'dark'):
            new_mode = target
        else:
            raise ValueError(f"Expected 'light', 'dark', bool, or None, got {target!r}")

        if new_mode != self._mode:
            self._mode = new_mode
            self._palette = None
            self._notify_change()
        return self
