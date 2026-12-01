from __future__ import annotations

from typing import Any

from ..asset_entry import AssetEntry, AssetOrigin
from ..bundle_context import BundleContext
from .animation_handler import AnimationSectionHandler


class TilesetSectionHandler:
    """Обрабатывает секцию 'tileset' или 'tilesets' в манифесте и кэширует словарь тайлов."""
    priority: int = 60

    def can_handle(self, section_key: str) -> bool:
        return section_key in ('tileset', 'tilesets')

    def handle(self, section_key: str, value: Any, ctx: BundleContext) -> None:
        if not isinstance(value, dict):
            return

        # Поддержка как одиночного {tileset: {id: rts_nature, tiles: ...}},
        # так и словаря {tilesets: {rts_nature: {...}, ms_dark: {...}}}
        items = (
            {str(value.get('id') or ctx.default_name): value}
            if section_key == 'tileset'
            else value
        )

        for ts_id, ts_cfg in items.items():
            if not isinstance(ts_cfg, dict):
                continue

            clean_ts = dict(ts_cfg)
            tiles = clean_ts.get('tiles')
            if isinstance(tiles, dict):
                compiled_tiles: dict[int, Any] = {}
                for raw_tid, spec in tiles.items():
                    tid = int(raw_tid)
                    if isinstance(spec, dict) and 'frames' in spec:
                        # Авто-компиляция анимированного тайла в кэш 'animations'
                        clip_name = f'tile_anim:{ts_id}:{tid}'
                        compiled_clip = AnimationSectionHandler._compile_clip(
                            spec, clip_name=clip_name, ctx=ctx
                        )
                        ctx.cache.put(
                            AssetEntry(
                                kind='animations',
                                origin=AssetOrigin.CLIP,
                                value=compiled_clip,
                                aliases=(clip_name,),
                            ),
                            scope=ctx.scope,
                            allow_ambiguous=True,
                        )
                        tile_copy = dict(spec)
                        tile_copy['animation'] = clip_name
                        compiled_tiles[tid] = tile_copy
                    else:
                        compiled_tiles[tid] = spec
                clean_ts['tiles'] = compiled_tiles

            ctx.cache.put(
                AssetEntry(
                    kind='tilesets',
                    origin=AssetOrigin.FILE,
                    value=clean_ts,
                    aliases=(str(ts_id),),
                ),
                scope=ctx.scope,
                allow_ambiguous=True,
            )


class MapSectionHandler:
    """Обрабатывает секцию 'map' или 'maps' в манифесте и кэширует описание карты."""
    priority: int = 70

    def can_handle(self, section_key: str) -> bool:
        return section_key in ('map', 'maps')

    def handle(self, section_key: str, value: Any, ctx: BundleContext) -> None:
        if not isinstance(value, dict):
            return

        items = (
            {str(value.get('id') or value.get('name') or ctx.default_name): value}
            if section_key == 'map'
            else value
        )

        for map_id, map_cfg in items.items():
            if not isinstance(map_cfg, dict):
                continue
            ctx.cache.put(
                AssetEntry(
                    kind='maps',
                    origin=AssetOrigin.FILE,
                    value=dict(map_cfg),
                    aliases=(str(map_id),),
                ),
                scope=ctx.scope,
                allow_ambiguous=True,
            )
