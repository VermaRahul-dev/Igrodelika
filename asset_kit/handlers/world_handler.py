from __future__ import annotations

from pathlib import Path
from typing import Any

from ..bundle_context import BundleContext
from .model_handler import ModelSectionHandler
from .tilemap_handler import TilesetSectionHandler


class WorldSectionHandler:
    priority: int = 80
    kind: str = 'worlds'

    def can_handle(self, section_key: str) -> bool:
        return section_key in ('world', 'worlds')

    def handle(self, section_key: str, value: Any, ctx: BundleContext) -> dict[str, Any]:
        if not isinstance(value, dict):
            return {}

        if section_key == 'world':
            key = str(value.get('id') or value.get('name') or ctx.default_name).strip()
            items: dict[str, Any] = {key: value}
        else:
            items = value

        out: dict[str, Any] = {}
        side_tilesets: dict[str, Any] = {}
        side_anims: dict[str, Any] = {}
        side_models: dict[str, Any] = {}
        side_textures: dict[str, Any] = {}
        side_anims3d: dict[str, Any] = {}

        for world_id, cfg in items.items():
            if not isinstance(cfg, dict):
                continue

            wid = str(world_id).strip()
            spec = dict(cfg)
            spec.setdefault('id', wid)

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

        return out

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
        ts_handler = TilesetSectionHandler()
        resolved_ts: dict[str, Any] = {}

        raw_single = spec.pop('tileset', None)
        raw_multi = spec.get('tilesets')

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
                target = f'{name}.tileset' if not Path(name).suffix else name
                raw_dict, _ = ctx.io.load_dict(target, kind='tilesets')
                section = 'tileset' if 'tileset' in raw_dict else ('tilesets' if 'tilesets' in raw_dict else 'tileset')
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
            spec['tilesets'] = resolved_ts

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
