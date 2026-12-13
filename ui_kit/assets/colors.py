"""Цветовые хелперы для сериализации Theme."""
from __future__ import annotations
from typing import Any


def hex_to_rgba(hex_str: str) -> tuple[float, float, float, float]:
    """'#rgb' / '#rgba' / '#rrggbb' / '#rrggbbaa' -> (r, g, b, a) в 0..1."""
    h = hex_str.lstrip('#')
    if len(h) in (3, 4):
        h = ''.join(c * 2 for c in h)
    if len(h) == 6:
        h += 'ff'
    if len(h) != 8:
        raise ValueError(f"Invalid hex color: {hex_str!r}")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4, 6))


def hex_to_rgb(hex_str: str) -> tuple[float, float, float]:
    """'#rgb' / '#rrggbb' -> (r, g, b) в 0..1."""
    r, g, b, _ = hex_to_rgba(hex_str)
    return (r, g, b)


def color_to_hex(value: tuple[float, float, float, float], include_alpha: bool = False) -> str:
    """RGBA tuple -> '#rrggbb' (или '#rrggbbaa', если include_alpha=True)."""
    r, g, b = value[:3]
    hex_rgb = '#{:02x}{:02x}{:02x}'.format(
        int(round(r * 255)), int(round(g * 255)), int(round(b * 255)),
    )
    if include_alpha and len(value) >= 4:
        a = value[3]
        return f"{hex_rgb}{int(round(a * 255)):02x}"
    return hex_rgb


def normalize_color(value: Any) -> tuple[float, float, float, float]:
    """hex / (r,g,b) / (r,g,b,a) -> RGBA tuple в 0..1."""
    if isinstance(value, str):
        return hex_to_rgba(value)
    if isinstance(value, (list, tuple)):
        if len(value) == 3:
            r, g, b = value
            return (float(r), float(g), float(b), 1.0)
        if len(value) == 4:
            return tuple(float(v) for v in value)
    raise ValueError(f"Unsupported color format: {value!r}")
