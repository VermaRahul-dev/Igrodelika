"""UI package: theme, style, asset manager, styled widgets, convenience layer."""
from __future__ import annotations

from asset_kit.manager.asset_manager import AssetManager
from asset_kit.io.asset_io import AssetIO
from bootstrap import get_assets

from .assets import (
    DEFAULT_MODE,
    DEFAULT_SEED,
    Style,
    Theme,
    WidgetTracker,
)
from .ui import UI
from .widgets import *
from . import widgets as _widgets

__all__ = [
    # Theme & Style
    'Theme',
    'DEFAULT_SEED',
    'DEFAULT_MODE',
    'Style',
    # Assets & Tracking
    'AssetManager',
    'AssetIO',
    'WidgetTracker',
    # UI
    'UI',
    # Widgets
    *_widgets.__all__,
]

# Initialize shared AssetManager, load styles, and apply default theme
get_assets()
