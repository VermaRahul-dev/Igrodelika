from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from ..context import BundleContext
from .model_handler import ModelSectionHandler
from .tilemap_handler import TilesetSectionHandler
from .object_type_handler import ObjectTypeSectionHandler

def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge `override` on top of `base` without mutating inputs."""
    result: dict[str, Any] = dict(base)
    for key, val in override.items():
        if (
            key in result
            and isinstance(result[key], dict)
            and isinstance(val, dict)
        ):
            result[key] = _deep_merge(result[key], val)
        else:
            result[key] = val
    return result

class WorldSectionHandler:
    priority: int = 80
    kind: str = 'worlds'

    _ROOT_HINT_KEYS: tuple[str, ...] = ('rows', 'cols', 'layers')


    def normalize_root(self, raw: dict[str, Any]) -> dict[str, Any]:
        """Wrap flat world manifests into `{'world': ...}` preserving top-level `shared` and object types."""
        if 'world' in raw or 'worlds' in raw:
            return raw

        has_world_keys = any(k in raw for k in self._ROOT_HINT_KEYS)
        if not has_world_keys and 'shared' not in raw:
            return raw

        data = dict(raw)
        top_obj_type = data.pop('object_type', None)
        top_obj_types = data.pop('object_types', None)
        top_shared = data.pop('shared', None)
        if isinstance(top_shared, dict):
            data = _deep_merge(top_shared, data)

        result: dict[str, Any] = {'world': data}
        if top_obj_type is not None:
            result['object_type'] = top_obj_type
        if top_obj_types is not None:
            result['object_types'] = top_obj_types
        return result

    def handle(self, section_key: str, value: Any, ctx: BundleContext) -> dict[str, Any]:
        if not isinstance(value, dict):
            return {}

        top_shared = ctx.extra.get('__root_shared__')
        if not isinstance(top_shared, dict):
            top_shared = None

        if section_key == 'world':
            items: dict[str, Any] = {ctx.default_name: value}
        else:
            items = {
                k: v for k, v in value.items()
                if str(k).strip() != 'shared'
            }

        out: dict[str, Any] = {}
        side_tilesets: dict[str, Any] = {}
        side_anims: dict[str, Any] = {}
        side_models: dict[str, Any] = {}
        side_textures: dict[str, Any] = {}
        side_anims3d: dict[str, Any] = {}
        side_object_types: dict[str, Any] = {}

        for world_id, cfg in items.items():
            if not isinstance(cfg, dict):
                continue

            wid = str(world_id).strip()
            merged_cfg = _deep_merge(top_shared, cfg) if top_shared else dict(cfg)
            spec = self._apply_world_shared(merged_cfg, ctx, side_object_types)
            spec['id'] = wid

            wtype = self._detect_type(spec)
            spec['type'] = wtype

            if wtype == '3d':
                self._process_3d_world(spec, ctx, side_models, side_textures, side_anims3d)
            elif wtype == '2d':
                self._process_2d_world(spec, ctx)
            else:
                self._process_tile_world(spec, ctx, side_tilesets, side_anims)

            out[wid] = spec

        if side_tilesets:
            out['__tilesets__'] = side_tilesets
        if side_anims:
            out['__animations__'] = side_anims
        if side_models:
            out['__models__'] = side_models
        if side_textures:
            out['__textures__'] = side_textures
        if side_anims3d:
            out['__animations3d__'] = side_anims3d
        if side_object_types:
            out['__object_types__'] = side_object_types

        return out

    def can_handle(self, section_key: str) -> bool:
        return section_key in ('world', 'worlds')


    @classmethod
    def _apply_world_shared(
        cls,
        raw_spec: dict[str, Any],
        ctx: BundleContext,
        side_object_types: dict[str, Any],
    ) -> dict[str, Any]:
        """Resolve `world.shared` into nested `maps`, normalize `layers.shared`, and expand `spawn`/`objects`."""
        spec = dict(raw_spec)
        world_shared = spec.pop('shared', None)

        if isinstance(world_shared, dict):
            maps_bucket = spec.get('maps')
            if isinstance(maps_bucket, dict):
                merged_maps: dict[str, Any] = {}
                for map_id, map_cfg in maps_bucket.items():
                    if isinstance(map_cfg, dict):
                        m_merged = _deep_merge(world_shared, map_cfg)
                        m_merged.pop('shared', None)
                        if isinstance(m_merged.get('layers'), dict):
                            m_merged['layers'] = cls._apply_layers_shared(m_merged['layers'])
                        merged_maps[map_id] = m_merged
                    else:
                        merged_maps[map_id] = map_cfg
                spec['maps'] = merged_maps
            else:
                spec = _deep_merge(world_shared, spec)
                spec.pop('shared', None)

        if isinstance(spec.get('layers'), dict):
            spec['layers'] = cls._apply_layers_shared(spec['layers'])

        root_types = cls._resolve_object_types_on_target(spec, ctx, side_object_types)
        cls._expand_spawns(spec, root_types)

        maps_bucket = spec.get('maps')
        if isinstance(maps_bucket, dict):
            for map_id, map_cfg in maps_bucket.items():
                if isinstance(map_cfg, dict):
                    map_types = cls._resolve_object_types_on_target(
                        map_cfg, ctx, side_object_types, inherited_types=root_types
                    )
                    cls._expand_spawns(map_cfg, map_types)
                    for obj in map_cfg.get('objects') or ():
                        if isinstance(obj, dict):
                            obj.setdefault('map', str(map_id))

        return spec


    @staticmethod
    def _resolve_object_types_on_target(
        target: dict[str, Any],
        ctx: BundleContext,
        side_object_types: dict[str, Any],
        inherited_types: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Collect `object_type` and `object_types` (inline or file refs) into a unified catalog."""
        ot_handler = ObjectTypeSectionHandler()
        catalog: dict[str, Any] = dict(inherited_types) if isinstance(inherited_types, dict) else {}

        raw_single = target.pop('object_type', None)
        raw_multi = target.get('object_types')

        refs: list[Any] = []
        if raw_single is not None:
            refs.append(raw_single)

        if isinstance(raw_multi, dict):
            parsed = ot_handler.handle('object_types', raw_multi, ctx)
            catalog.update(parsed)
            side_object_types.update(parsed)
        elif isinstance(raw_multi, list):
            for item in raw_multi:
                if isinstance(item, str):
                    refs.append(item)
                elif isinstance(item, dict):
                    parsed = ot_handler.handle('object_types', [item], ctx)
                    catalog.update(parsed)
                    side_object_types.update(parsed)
        elif isinstance(raw_multi, str):
            refs.append(raw_multi)

        for ref in refs:
            if isinstance(ref, str):
                name = ref.strip()
                if not name:
                    continue
                if name in side_object_types:
                    catalog[name] = side_object_types[name]
                    continue
                file_target = f'{name}.object' if not Path(name).suffix else name
                raw_dict, _ = ctx.io.load_dict(file_target, kind='object_types')
                section = (
                    'object_type'
                    if 'object_type' in raw_dict
                    else ('object_types' if 'object_types' in raw_dict else 'object_type')
                )
                payload = raw_dict.get(section, raw_dict)
                parsed = ot_handler.handle(section, payload, ctx)
                catalog.update(parsed)
                side_object_types.update(parsed)
            elif isinstance(ref, dict):
                parsed = ot_handler.handle('object_type', ref, ctx)
                catalog.update(parsed)
                side_object_types.update(parsed)

        if catalog:
            target['object_types'] = catalog
        return catalog

    @staticmethod
    def _apply_layers_shared(layers: dict[str, Any]) -> dict[str, Any]:
        """Merge `layers.shared` into every named layer dict and strip `shared`."""
        raw_layers = dict(layers)
        layer_shared = raw_layers.pop('shared', None)
        if not isinstance(layer_shared, dict):
            return raw_layers

        normalized: dict[str, Any] = {}
        for layer_name, layer_cfg in raw_layers.items():
            if isinstance(layer_cfg, dict):
                merged = _deep_merge(layer_shared, layer_cfg)
                merged.pop('shared', None)
                normalized[layer_name] = merged
            else:
                normalized[layer_name] = layer_cfg
        return normalized

    @staticmethod
    def _detect_type(spec: dict[str, Any]) -> str:
        raw_type = spec.get('type')
        if raw_type:
            return str(raw_type).strip().lower()
        if any(k in spec for k in ('models', 'camera', 'colliders', 'lighting')):
            return '3d'
        if any(k in spec for k in ('rows', 'cols', 'tileset', 'tilesets', 'layers')):
            return 'tile'
        return '2d'

    def _process_tile_world(
        self,
        spec: dict[str, Any],
        ctx: BundleContext,
        side_tilesets: dict[str, Any],
        side_anims: dict[str, Any],
    ) -> None:
        self._resolve_tilesets_on_target(spec, ctx, side_tilesets, side_anims)

        maps_bucket = spec.get('maps')
        if isinstance(maps_bucket, dict):
            for map_cfg in maps_bucket.values():
                if isinstance(map_cfg, dict):
                    self._resolve_tilesets_on_target(map_cfg, ctx, side_tilesets, side_anims)

    @staticmethod
    def _resolve_tilesets_on_target(
        target: dict[str, Any],
        ctx: BundleContext,
        side_tilesets: dict[str, Any],
        side_anims: dict[str, Any],
    ) -> None:
        ts_handler = TilesetSectionHandler()
        resolved_ts: dict[str, Any] = {}

        raw_single = target.pop('tileset', None)
        raw_multi = target.get('tilesets')

        refs: list[Any] = []
        if raw_single is not None:
            refs.append(raw_single)
        if isinstance(raw_multi, list):
            refs.extend(raw_multi)
        elif isinstance(raw_multi, dict):
            parsed = ts_handler.handle('tilesets', raw_multi, ctx)
            for ts_id, ts_data in parsed.items():
                anims = ts_data.pop('__animations__', None)
                if isinstance(anims, dict):
                    side_anims.update(anims)
                resolved_ts[ts_id] = ts_data
                side_tilesets[ts_id] = ts_data
        elif isinstance(raw_multi, str):
            refs.append(raw_multi)

        for ref in refs:
            if isinstance(ref, str):
                name = ref.strip()
                if not name:
                    continue
                if name in side_tilesets:
                    resolved_ts[name] = side_tilesets[name]
                    continue
                file_target = f'{name}.tileset' if not Path(name).suffix else name
                raw_dict, _ = ctx.io.load_dict(file_target, kind='tilesets')
                section = (
                    'tileset'
                    if 'tileset' in raw_dict
                    else ('tilesets' if 'tilesets' in raw_dict else 'tileset')
                )
                payload = raw_dict.get(section, raw_dict)
                parsed = ts_handler.handle(section, payload, ctx)
                for ts_id, ts_data in parsed.items():
                    anims = ts_data.pop('__animations__', None)
                    if isinstance(anims, dict):
                        side_anims.update(anims)
                    resolved_ts[ts_id] = ts_data
                    side_tilesets[ts_id] = ts_data
            elif isinstance(ref, dict):
                parsed = ts_handler.handle('tileset', ref, ctx)
                for ts_id, ts_data in parsed.items():
                    anims = ts_data.pop('__animations__', None)
                    if isinstance(anims, dict):
                        side_anims.update(anims)
                    resolved_ts[ts_id] = ts_data
                    side_tilesets[ts_id] = ts_data

        if resolved_ts:
            target['tilesets'] = resolved_ts

    def _process_3d_world(
        self,
        spec: dict[str, Any],
        ctx: BundleContext,
        side_models: dict[str, Any],
        side_textures: dict[str, Any],
        side_anims3d: dict[str, Any],
    ) -> None:
        m_handler = ModelSectionHandler()
        raw_models = spec.get('models')
        if not raw_models:
            return

        resolved_models: dict[str, Any] = {}
        if isinstance(raw_models, list):
            for entry in raw_models:
                if isinstance(entry, str):
                    name = entry.strip()
                    if not name:
                        continue
                    target = f'{name}.model' if not Path(name).suffix else name
                    raw_dict, _ = ctx.io.load_dict(target, kind='models')
                    payload = raw_dict.get('model', raw_dict)
                    parsed = m_handler.handle('model', payload, ctx)
                    self._collect_model_parsed(parsed, resolved_models, side_models, side_textures, side_anims3d)
        elif isinstance(raw_models, dict):
            parsed = m_handler.handle('models', raw_models, ctx)
            self._collect_model_parsed(parsed, resolved_models, side_models, side_textures, side_anims3d)

        if resolved_models:
            spec['models'] = resolved_models

    @staticmethod
    def _collect_model_parsed(
        parsed: dict[str, Any],
        resolved_models: dict[str, Any],
        side_models: dict[str, Any],
        side_textures: dict[str, Any],
        side_anims3d: dict[str, Any],
    ) -> None:
        texs = parsed.pop('__textures__', None)
        if isinstance(texs, dict):
            side_textures.update(texs)
        anims = parsed.pop('__animations3d__', None)
        if isinstance(anims, dict):
            side_anims3d.update(anims)
        for m_id, m_obj in parsed.items():
            resolved_models[m_id] = m_obj
            side_models[m_id] = m_obj

    @staticmethod
    def _process_2d_world(spec: dict[str, Any], ctx: BundleContext) -> None:
        raw_objects = spec.get('objects')
        if not isinstance(raw_objects, list):
            return
        for obj in raw_objects:
            if not isinstance(obj, dict):
                continue
            tex_ref = obj.get('texture') or obj.get('asset')
            if isinstance(tex_ref, str) and tex_ref.strip():
                tex = ctx.resolve_texture(tex_ref.strip())
                if tex is not None:
                    obj['_resolved_texture'] = tex


    @staticmethod
    def _expand_spawns(target: dict[str, Any], inherited_types: dict[str, Any] | None = None) -> None:
        """Merge `object_types[entry['type']]` with items in `spawn` and `objects`."""
        catalog: dict[str, Any] = {}
        if isinstance(inherited_types, dict):
            catalog.update(inherited_types)
        local_types = target.get('object_types')
        if isinstance(local_types, dict):
            catalog.update(local_types)
            target['object_types'] = catalog

        def _merge_entry(entry: dict[str, Any]) -> dict[str, Any]:
            type_key = str(entry.get('type') or '').strip()
            base_spec = catalog.get(type_key)
            if isinstance(base_spec, dict):
                merged = _deep_merge(base_spec, entry)
                merged.pop('type', None)
                return merged
            # Leave 'type' intact if not found locally so World.spawn_entity can resolve from AssetManager
            return dict(entry)

        existing_objects = target.get('objects')
        expanded: list[Any] = [
            _merge_entry(obj) if isinstance(obj, dict) else obj
            for obj in (existing_objects or [])
        ]

        raw_spawn = target.pop('spawn', None)
        if isinstance(raw_spawn, list) and raw_spawn:
            for entry in raw_spawn:
                if isinstance(entry, dict):
                    expanded.append(_merge_entry(entry))

        if expanded or 'objects' in target:
            target['objects'] = expanded
