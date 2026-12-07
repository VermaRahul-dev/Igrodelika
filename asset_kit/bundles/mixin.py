from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..asset_cache import CacheScope
from ..asset_entry import AssetEntry, AssetOrigin

if TYPE_CHECKING:
    from ..manager._protocol import AssetManagerProtocol


class BundleAssetMixin:
    """Bundle, atlas, model-bundle, and world-bundle loading & cache commit logic."""

    _ORIGIN_BY_KIND: dict[str, AssetOrigin] = {
        'textures': AssetOrigin.FILE,
        'animations': AssetOrigin.CLIP,
        'tilesets': AssetOrigin.FILE,
        'tilemaps': AssetOrigin.FILE,
        'models': AssetOrigin.FILE,
        'animations3d': AssetOrigin.CLIP,
        'worlds': AssetOrigin.FILE,
        'shaders': AssetOrigin.FILE,
    }

    def _commit_parsed_bundle(
        self: AssetManagerProtocol,
        parsed: dict[str, dict[str, Any]],
        *,
        scope: CacheScope = CacheScope.LOCAL,
        source_path: Path | None = None,
    ) -> dict[str, Any]:
        """Group aliases by object identity and commit parsed bundle assets into cache."""
        worlds_bucket = parsed.get('worlds')
        if isinstance(worlds_bucket, dict):
            for side_key, target_kind in (
                ('__tilesets__', 'tilesets'),
                ('__animations__', 'animations'),
                ('__models__', 'models'),
                ('__textures__', 'textures'),
                ('__animations3d__', 'animations3d'),
            ):
                side_data = worlds_bucket.pop(side_key, None)
                if isinstance(side_data, dict):
                    parsed.setdefault(target_kind, {}).update(side_data)

        tileset_bucket = parsed.get('tilesets')
        if isinstance(tileset_bucket, dict):
            for ts_val in tileset_bucket.values():
                if isinstance(ts_val, dict) and '__animations__' in ts_val:
                    side_anims = ts_val.pop('__animations__')
                    if isinstance(side_anims, dict):
                        parsed.setdefault('animations', {}).update(side_anims)

        models_bucket = parsed.get('models')
        if isinstance(models_bucket, dict):
            for side_key, target_kind in (
                ('__textures__', 'textures'),
                ('__shaders__', 'shaders'),
                ('__animations3d__', 'animations3d'),
            ):
                side_data = models_bucket.pop(side_key, None)
                if isinstance(side_data, dict):
                    parsed.setdefault(target_kind, {}).update(side_data)

        for kind, entries in parsed.items():
            if not isinstance(entries, dict):
                continue

            grouped: dict[int, tuple[Any, list[str]]] = {}
            for alias, val in entries.items():
                obj_id = id(val)
                if obj_id not in grouped:
                    grouped[obj_id] = (val, [])
                grouped[obj_id][1].append(str(alias))

            default_origin = self._ORIGIN_BY_KIND.get(kind, AssetOrigin.FILE)
            for val, aliases in grouped.values():
                origin = (
                    AssetOrigin.REGION
                    if (kind == 'textures' and any(':' in a for a in aliases))
                    else default_origin
                )
                self.cache.put(
                    AssetEntry(
                        kind=kind,
                        origin=origin,
                        value=val,
                        aliases=tuple(dict.fromkeys(aliases)),
                        source_path=source_path if origin == AssetOrigin.FILE else None,
                    ),
                    scope=scope,
                    allow_ambiguous=True,
                )

        return parsed

    def load_bundle(
        self: AssetManagerProtocol,
        target: str | Path,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> dict[str, Any]:
        raw, resolved_path = self.bundles.load(target, force=force)
        parsed = self.bundles.parse(
            raw,
            default_name=resolved_path.stem,
            scope=scope,
            force=force,
            cache=self.cache,
        )
        return self._commit_parsed_bundle(parsed, scope=scope, source_path=resolved_path)

    def load_atlas(
        self: AssetManagerProtocol,
        target: str | Path,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> dict[str, Any]:
        return self.load_bundle(target, scope=scope, force=force)

    def register_asset_bundle(
        self: AssetManagerProtocol,
        raw: dict[str, Any],
        default_name: str = 'default',
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> dict[str, Any]:
        parsed = self.bundles.parse(
            raw,
            default_name=default_name,
            scope=scope,
            force=force,
            cache=self.cache,
        )
        return self._commit_parsed_bundle(parsed, scope=scope)

    def load_model_bundle(
        self: AssetManagerProtocol,
        target: str | Path,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> Any:
        key = str(target).strip()
        if not force:
            cached = self.cache.get('models', key)
            if cached is not None:
                return cached.value
        parsed = self.load_bundle(target, scope=scope, force=force)
        models_bucket = parsed.get('models', {})
        if key in models_bucket:
            return models_bucket[key]
        stem = Path(key).stem
        if stem in models_bucket:
            return models_bucket[stem]
        if models_bucket:
            return next(iter(models_bucket.values()))
        raise FileNotFoundError(f'No model entries found in bundle {target!r}.')

    def load_world_bundle(
        self: AssetManagerProtocol,
        target: str | Path,
        scope: CacheScope = CacheScope.LOCAL,
        force: bool = False,
    ) -> dict[str, Any]:
        key = str(target).strip()
        if not force:
            cached = self.cache.get('worlds', key)
            if cached is not None:
                return cached.value
        parsed = self.load_bundle(target, scope=scope, force=force)
        worlds_bucket = parsed.get('worlds', {})
        if key in worlds_bucket:
            return worlds_bucket[key]
        stem = Path(key).stem
        if stem in worlds_bucket:
            return worlds_bucket[stem]
        if worlds_bucket:
            return next(iter(worlds_bucket.values()))
        raise FileNotFoundError(f'No world entries found in bundle {target!r}.')
