from __future__ import annotations

from kivy.config import Config
from kivy.core.window import Window
from kivy.metrics import Metrics

from asset_kit.screen_metrics import ScreenMetrics


def sync_kivy_metrics() -> ScreenMetrics:
    """Read display parameters from Kivy and register them as shared ScreenMetrics."""
    density = float(getattr(Metrics, 'density', 1.0) or 1.0)
    font_scale = float(getattr(Metrics, 'fontscale', 1.0) or 1.0) * density
    dpi = float(getattr(Metrics, 'dpi', 96.0) or 96.0)

    if getattr(Window, '_win', None) is not None:
        w, h = Window.size
    else:
        w = Config.getint('graphics', 'width') or 800
        h = Config.getint('graphics', 'height') or 600

    metrics = ScreenMetrics(
        width=int(w),
        height=int(h),
        density=density,
        font_scale=font_scale,
        dpi=dpi,
    )
    ScreenMetrics.shared = metrics
    return metrics
