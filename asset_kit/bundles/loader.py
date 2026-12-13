from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..asset_cache import CacheScope
from ..io.asset_io import AssetIO
from graphic_kit.textures.texture import Texture
from .context import BundleContext, BundleSectionHandler
from .handlers import (
    AnimationSectionHandler,
    MapSectionHandler,
    ModelSectionHandler,
    ShaderSectionHandler,
    TextureSectionHandler,
    TilesetSectionHandler,
    ObjectTypeSectionHandler,
    WorldSectionHandler,
)


class BundleLoader:
    """Parses bundle manifests into normalized asset dictionaries without writing to cache."""

    DEFAULT_MANIFEST_KINDS: tuple[str, ...] = (
        'textures',
        'shaders',
        'animations',
        'images',
        'styles',
        'tilesets',
        'tilemaps',
        'models',
        'object_types',
        'worlds',
    )

    DEFAULT_SUFFIX_BY_KIND: dict[str, str] = {
        'models': '.model',
        'worlds': '.world',
        'shaders': '.shader',
        'object_types': '.object'
    }

    def __init__(
        self,
        io: AssetIO,
        handlers: list[BundleSectionHandler] | None = None,
    ) -> None:
        self.io = io
        self._handlers: list[BundleSectionHandler] = []
        self._loaded_manifests: dict[str, tuple[dict[str, Any], Path]] = {}

        default_handlers = (
            handlers
            if handlers is not None
            else [
                TextureSectionHandler(),
                ShaderSectionHandler(),
                AnimationSectionHandler(),
                TilesetSectionHandler(),
                MapSectionHandler(),
                ModelSectionHandler(),
                ObjectTypeSectionHandler(),
                WorldSectionHandler(),
            ]
        )
        for h in default_handlers:
            self.register_handler(h)

    def register_handler(self, handler: BundleSectionHandler) -> None:
        """Register a section handler sorted by ascending priority."""
        self._handlers.append(handler)
        self._handlers.sort(key=lambda h: getattr(h, 'priority', 100))

    def load(
        self,
        target: str | Path,
        force: bool = False,
    ) -> tuple[dict[str, Any], Path]:
        """Read a manifest file (by name or Path) and return ``(raw_dict, resolved_path)``."""
        key = str(target).strip()
        if not force and key in self._loaded_manifests:
            return self._loaded_manifests[key]

        raw, resolved_path = self._read_manifest(target)
        self._loaded_manifests[str(resolved_path)] = (raw, resolved_path)
        self._loaded_manifests[key] = (raw, resolved_path)
        return raw, resolved_path

    def parse(
        self,
        raw: dict[str, Any],
        *,
        default_name: str = 'default',
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
        cache: Any = None,
    ) -> dict[str, dict[str, Any]]:
        """Parse an in-memory manifest dict into ``{kind: {alias: asset_value}}``."""
        if not isinstance(raw, dict):
            return {}

        parsed: dict[str, dict[str, Any]] = {}
        ctx = BundleContext(
            io=self.io,
            default_name=default_name,
            scope=scope,
            force=force,
            resolve_texture=self._make_resolver(parsed, cache),
        )

        for handler in self._handlers:
            norm_fn = getattr(handler, 'normalize_root', None)
            if callable(norm_fn):
                raw = norm_fn(raw)

        if isinstance(raw.get('shared'), dict):
            ctx.extra['__root_shared__'] = raw['shared']

        for handler in self._handlers:
            target_kind = getattr(handler, 'kind', '')
            for section_key, value in raw.items():
                if not handler.can_handle(section_key):
                    continue
                result = handler.handle(section_key, value, ctx)
                if not isinstance(result, dict) or not result:
                    continue

                if target_kind:
                    parsed.setdefault(target_kind, {}).update(result)
                else:
                    for k, v in result.items():
                        if isinstance(v, dict):
                            parsed.setdefault(k, {}).update(v)

        return parsed


    @staticmethod
    def _make_resolver(
        parsed: dict[str, dict[str, Any]],
        cache: Any = None,
    ) -> Callable[[str], Texture | None]:
        def _resolve(name: str) -> Texture | None:
            tex_bucket = parsed.get('textures')
            if tex_bucket and name in tex_bucket:
                val = tex_bucket[name]
                if isinstance(val, Texture):
                    return val

            if cache is not None:
                cached = cache.get('textures', name)
                if cached is not None and isinstance(cached.value, Texture):
                    return cached.value
            return None

        return _resolve

    def clear_manifest_history(self) -> None:
        """Clear the record of already-read manifest files."""
        self._loaded_manifests.clear()

    def _read_manifest(self, target: str | Path) -> tuple[dict[str, Any], Path]:
        if isinstance(target, Path):
            return self.io.load_dict(target)

        if self.io.resolver is None:
            raise RuntimeError('AssetPathResolver is required when loading bundle by str name.')

        has_suffix = bool(Path(target).suffix)
        for kind in self.DEFAULT_MANIFEST_KINDS:
            suffix = self.DEFAULT_SUFFIX_BY_KIND.get(kind, '') if not has_suffix else ''
            lookup = f'{target}{suffix}'
            path = self.io.resolver.find(kind, lookup)
            if path is not None:
                return self.io.load_dict(path)

        raise FileNotFoundError(f'Asset bundle {target!r} not found.')


__all__ = [
    'BundleLoader',
]
