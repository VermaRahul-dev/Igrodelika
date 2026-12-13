# --- asset_kit/__init__.py ---
from __future__ import annotations

from .asset_cache import AssetCache, CacheScope
from .asset_entry import AssetEntry, AssetOrigin
from .manager.asset_manager import AssetManager
from .io.asset_io import AssetIO
from .localization import LocalizationStore
from .path_resolver import AssetPathResolver
from .screen_metrics import ScreenMetrics
from graphic_kit.textures.texture import Texture

__all__ = [
    'AssetManager',
    'AssetIO',
    'AssetCache',
    'CacheScope',
    'AssetEntry',
    'AssetOrigin',
    'AssetPathResolver',
    'LocalizationStore',
    'ScreenMetrics',
    'Texture',
]

# Инициализируем shared-менеджер в самом конце, когда все классы пакета уже загружены
from bootstrap import get_assets
get_assets()
