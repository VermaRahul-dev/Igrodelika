from __future__ import annotations

from typing import Any

from ..bundle_context import BundleContext
from .animation_handler import AnimationSectionHandler


class TilesetSectionHandler:
    """Parses 'tileset' or 'tilesets' section and extracts inline tile animations."""
    priority: int = 60
    kind: str = 'tilesets'

    def can_handle(self, section_key: str) -> bool:
        return section_key in ('tileset', 'tilesets')

    def handle(self, section_key: str, value: Any, ctx: BundleContext) -> dict[str, Any]:
        if not isinstance(value, dict):
            return {}

        items = (
            {str(value.get('id') or ctx.default_name): value}
            if section_key == 'tileset'
            else value
        )

        out: dict[str, Any] = {}
        for ts_id, ts_cfg in items.items():
            if not isinstance(ts_cfg, dict):
                continue

            clean_ts = dict(ts_cfg)
            side_anims: dict[str, Any] = {}
            tiles = clean_ts.get('tiles')

            if isinstance(tiles, dict):
                compiled_tiles: dict[int, Any] = {}
                for raw_tid, spec in tiles.items():
                    tid = int(raw_tid)
                    if isinstance(spec, dict) and ('frames' in spec or 'uv_size' in spec):
                        clip_name = f'tile_anim:{ts_id}:{tid}'
                        side_anims[clip_name] = AnimationSectionHandler._compile_clip(
                            spec, clip_name=clip_name, ctx=ctx
                        )
                        tile_copy = dict(spec)
                        tile_copy['animation'] = clip_name
                        compiled_tiles[tid] = tile_copy
                    else:
                        compiled_tiles[tid] = spec
                clean_ts['tiles'] = compiled_tiles

            if side_anims:
                clean_ts['__animations__'] = side_anims

            out[str(ts_id)] = clean_ts

        return out


class MapSectionHandler:
    """Parses 'map' or 'maps' section into normalized map dicts."""
    priority: int = 70
    kind: str = 'tilemaps'

    def can_handle(self, section_key: str) -> bool:
        return section_key in ('map', 'maps')

    def handle(self, section_key: str, value: Any, ctx: BundleContext) -> dict[str, Any]:
        if not isinstance(value, dict):
            return {}

        items = (
            {str(value.get('id') or value.get('name') or ctx.default_name): value}
            if section_key == 'map'
            else value
        )

        out: dict[str, Any] = {}
        for map_id, map_cfg in items.items():
            if isinstance(map_cfg, dict):
                out[str(map_id)] = dict(map_cfg)
        return out
