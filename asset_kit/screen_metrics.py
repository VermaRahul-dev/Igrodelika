from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

_PASSTHROUGH_UNITS: frozenset[str] = frozenset({'%', 'em', 'rem', 'vh', 'vw'})
_STR_METRIC_RE = re.compile(
    r'^\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s*([a-zA-Z%]+)\s*$'
)


@dataclass
class ScreenMetrics:
    """Platform-agnostic display metrics and unit converter."""

    width: int = 800
    height: int = 600
    density: float = 1.0
    font_scale: float = 1.0
    dpi: float = 96.0

    shared: 'ScreenMetrics | None' = None

    def __post_init__(self) -> None:
        if ScreenMetrics.shared is None:
            ScreenMetrics.shared = self

    def dp(self, val: float | int) -> float:
        return float(val) * self.density

    def sp(self, val: float | int) -> float:
        return float(val) * self.font_scale

    def pt(self, val: float | int) -> float:
        return float(val) * (self.dpi / 72.0)

    def inch(self, val: float | int) -> float:
        return float(val) * self.dpi

    def cm(self, val: float | int) -> float:
        return float(val) * (self.dpi / 2.54)

    def mm(self, val: float | int) -> float:
        return float(val) * (self.dpi / 25.4)

    def detect_qualifiers(self) -> tuple[str, str]:
        """Compute `(screen, density)` bucket qualifiers from current width, height, and density."""
        d = self.density or 1.0
        if d >= 3.0:
            density_bucket = 'xxhdpi'
        elif d >= 2.0:
            density_bucket = 'xhdpi'
        elif d >= 1.5:
            density_bucket = 'hdpi'
        elif d >= 1.0:
            density_bucket = 'mdpi'
        else:
            density_bucket = 'ldpi'

        min_dp = min(self.width, self.height) / d
        if min_dp >= 720:
            screen_bucket = 'xlarge'
        elif min_dp >= 600:
            screen_bucket = 'large'
        elif min_dp >= 360:
            screen_bucket = 'normal'
        else:
            screen_bucket = 'small'

        return screen_bucket, density_bucket

    def resolve(self, value: Any, default_unit: str | None = None) -> Any:
        converters = {
            'dp': self.dp,
            'sp': self.sp,
            'pt': self.pt,
            'cm': self.cm,
            'mm': self.mm,
            'in': self.inch,
            'px': float,
        }

        if default_unit is not None and isinstance(value, (int, float)) and not isinstance(value, bool):
            conv = converters.get(default_unit.lower())
            return conv(value) if conv is not None else value

        if isinstance(value, str):
            m = _STR_METRIC_RE.match(value)
            if m:
                num_str, unit = m.group(1), m.group(2).lower()
                num = float(num_str) if ('.' in num_str or 'e' in num_str.lower()) else int(num_str)
                if unit in converters:
                    return converters[unit](num)
                if unit in _PASSTHROUGH_UNITS:
                    return (num, unit)
            return value

        if isinstance(value, tuple) and len(value) == 2:
            num, unit = value
            if isinstance(num, (int, float)) and not isinstance(num, bool) and isinstance(unit, str):
                u = unit.lower()
                if u in converters:
                    return converters[u](num)
                if u in _PASSTHROUGH_UNITS:
                    return value

        return value


# Backward-compatible module-level functions delegating to ScreenMetrics.shared
def get_metrics() -> ScreenMetrics:
    if ScreenMetrics.shared is None:
        ScreenMetrics.shared = ScreenMetrics()
    return ScreenMetrics.shared


def is_unit_tuple(value: Any) -> bool:
    if not (isinstance(value, tuple) and len(value) == 2):
        return False
    num, unit = value
    if not (isinstance(num, (int, float)) and not isinstance(num, bool)) or not isinstance(unit, str):
        return False
    return unit.lower() in {'dp', 'sp', 'pt', 'cm', 'mm', 'in', 'px'} | _PASSTHROUGH_UNITS


def resolve_metric(value: Any, default_unit: str | None = None) -> Any:
    return get_metrics().resolve(value, default_unit=default_unit)


def resolve_metric_deep(value: Any, default_unit: str | None = None) -> Any:
    if isinstance(value, list):
        return [resolve_metric_deep(v, default_unit=default_unit) for v in value]
    if isinstance(value, tuple):
        if is_unit_tuple(value):
            return resolve_metric(value, default_unit=default_unit)
        return tuple(resolve_metric_deep(v, default_unit=default_unit) for v in value)
    return resolve_metric(value, default_unit=default_unit)


def resolve_relative_metric(
    value: Any,
    base_size: float,
    viewport_size: tuple[float, float] | None = None,
    font_size: float | None = None,
) -> float | None:
    val = resolve_metric(value)
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)
    if not is_unit_tuple(val):
        return None
    num, unit = val
    u = unit.lower()
    if u == '%':
        return float(base_size) * (float(num) / 100.0)
    if u == 'vw' and viewport_size is not None:
        return float(viewport_size[0]) * (float(num) / 100.0)
    if u == 'vh' and viewport_size is not None:
        return float(viewport_size[1]) * (float(num) / 100.0)
    if u in ('em', 'rem') and font_size is not None:
        return float(font_size) * float(num)
    return None


def detect_screen_qualifiers() -> tuple[str, str]:
    return get_metrics().detect_qualifiers()
