from __future__ import annotations

from pathlib import Path
from typing import Any

from .asset_cache import AssetCache, CacheScope
from .bundle_context import BundleContext, BundleSectionHandler
from .handlers import AnimationSectionHandler, TextureSectionHandler, MapSectionHandler,TilesetSectionHandler
from .io.asset_io import AssetIO


class BundleLoader:
    """Orchestrates bundle manifest loading by delegating sections to registered handlers."""

    DEFAULT_MANIFEST_KINDS: tuple[str, ...] = ('textures', 'animations', 'images', 'styles', 'maps', 'tilesets')

    def __init__(
        self,
        io: AssetIO,
        cache: AssetCache,
        handlers: list[BundleSectionHandler] | None = None,
    ) -> None:
        self.io = io
        self.cache = cache
        self._handlers: list[BundleSectionHandler] = []
        self._loaded_manifests: dict[str, dict[str, Any]] = {}

        default_handlers = handlers if handlers is not None else [
            TextureSectionHandler(),
            AnimationSectionHandler(),
            TilesetSectionHandler(),
            MapSectionHandler(),
        
        ]
        for h in default_handlers:
            self.register_handler(h)

    def register_handler(self, handler: BundleSectionHandler) -> None:
        """Register a section handler sorted by ascending priority."""
        self._handlers.append(handler)
        self._handlers.sort(key=lambda h: getattr(h, 'priority', 100))

    def load(
        self,
        target: str | Path,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> dict[str, Any]:
        """Load a manifest file (by name or Path) and register its assets into `cache`."""
        key = str(target).strip()
        if not force and key in self._loaded_manifests:
            return self._loaded_manifests[key]

        raw, resolved_path = self._read_manifest(target)
        self.register_dict(raw, default_name=resolved_path.stem, scope=scope, force=force)

        self._loaded_manifests[str(resolved_path)] = raw
        self._loaded_manifests[key] = raw
        return raw

    def register_dict(
        self,
        raw: dict[str, Any],
        default_name: str = 'default',
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> dict[str, Any]:
        """Register an in-memory manifest dictionary into `cache`."""
        if not isinstance(raw, dict):
            return {}

        ctx = BundleContext(
            io=self.io,
            cache=self.cache,
            default_name=default_name,
            scope=scope,
            force=force,
        )

        for handler in self._handlers:
            for section_key, value in raw.items():
                if handler.can_handle(section_key):
                    handler.handle(section_key, value, ctx)

        return raw

    def clear_manifest_history(self) -> None:
        """Clear the record of already-parsed manifest files."""
        self._loaded_manifests.clear()

    def _read_manifest(self, target: str | Path) -> tuple[dict[str, Any], Path]:
        if isinstance(target, Path):
            return self.io.load_dict(target)

        if self.io.resolver is None:
            raise RuntimeError('AssetPathResolver is required when loading bundle by str name.')

        for kind in self.DEFAULT_MANIFEST_KINDS:
            path = self.io.resolver.find(kind, target)
            if path is not None:
                return self.io.load_dict(path)

        raise FileNotFoundError(f'Asset bundle {target!r} not found.')


__all__ = [
    'BundleLoader',
]
