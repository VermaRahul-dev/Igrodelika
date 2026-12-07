from __future__ import annotations

from collections.abc import Callable

from ..bundles.mixin import BundleAssetMixin
from .base import BaseAssetManager
from .media_mixin import MediaAssetsMixin
from .ui_mixin import UIAssetsMixin


class AssetManager(
    BundleAssetMixin,
    UIAssetsMixin,
    MediaAssetsMixin,
    BaseAssetManager,
):
    """Unified, platform-agnostic asset manager for game and UI resources."""

    shared: AssetManager | None = None
    _default_factory: Callable[[], AssetManager] | None = None


__all__ = [
    'AssetManager',
    'BaseAssetManager',
    'UIAssetsMixin',
    'MediaAssetsMixin',
]
