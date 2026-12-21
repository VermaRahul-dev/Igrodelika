"""Stateless declarative builder for `TileWorld` maps, layers, tilesets, and entities."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from game_kit.world.world_builder import WorldBuilder
from game_kit.worlds.tile.builder import TileObjectBuilder

if TYPE_CHECKING:
    from game_kit.worlds.tile.map.tile_map import TileMap
    from game_kit.worlds.tile.tile_object import TileGameObject
    from game_kit.worlds.tile.tile_world import TileWorld


class TileWorldBuilder(WorldBuilder):
    """Stateless builder populating `TileWorld` maps and `TileGameObject` entities from a manifest."""

    @classmethod
    def build_environment(cls, world: TileWorld, cfg: dict[str, Any]) -> None:  # type: ignore[override]
        """Build one or multiple `TileMap` instances, visual layers, and tilesets from `cfg`."""
        if not cfg:
            return

        maps_bucket = cfg.get("maps")
        if isinstance(maps_bucket, dict) and maps_bucket:
            first_map_id: str | None = None
            collected_objects: list[Any] = list(cfg.get("objects") or [])

            for m_key, m_cfg in maps_bucket.items():
                if not isinstance(m_cfg, dict):
                    continue
                mid = str(m_key)
                if first_map_id is None:
                    first_map_id = mid
                cls.build_single_map(world, mid, m_cfg)

                for obj in m_cfg.get("objects") or ():
                    if isinstance(obj, dict):
                        obj_copy = dict(obj)
                        obj_copy.setdefault("map", mid)
                        collected_objects.append(obj_copy)

            if collected_objects:
                cfg["objects"] = collected_objects

            target_active = str(cfg.get("active_map") or first_map_id or "default")
            if target_active in world.maps:
                world.set_active_map(target_active)
            return

        map_id = str(cfg.get("id") or cfg.get("name") or "default")
        cls.build_single_map(world, map_id, cfg)
        world.set_active_map(map_id)

    @classmethod
    def build_single_map(cls, world: TileWorld, map_id: str, cfg: dict[str, Any]) -> TileMap:
        """Build and register a single `TileMap` instance from a normalized map spec."""
        rows = int(cfg.get("rows", 10))
        cols = int(cfg.get("cols", 10))
        fog_enabled = bool(cfg.get("fog_enabled", False))
        hazards_enabled = bool(cfg.get("hazards_enabled", False))
        default_move_cost = cfg.get("default_move_cost", 1.0)

        tmap = world.build_map(
            map_id,
            rows=rows,
            cols=cols,
            fog_enabled=fog_enabled,
            hazards_enabled=hazards_enabled,
            default_move_cost=default_move_cost,
            set_active=False,
        )

        tilesets_map = cfg.get("tilesets")
        if isinstance(tilesets_map, dict):
            tmap.tilesets = dict(tilesets_map)

        default_ts_name = cfg.get("default_tileset")
        if default_ts_name is None and len(tmap.tilesets) == 1:
            default_ts_name = next(iter(tmap.tilesets.keys()))

        layers_cfg = cfg.get("layers")
        if isinstance(layers_cfg, dict):
            for layer_name, lcfg in layers_cfg.items():
                if not isinstance(lcfg, dict):
                    continue
                lname = str(layer_name)
                tmap.add_visual_layer(
                    lname,
                    z_index=int(lcfg.get("z_index", 0)),
                    default=lcfg.get("default", 0),
                    visible=bool(lcfg.get("visible", True)),
                    shader=lcfg.get("shader"),
                    blocks_move=bool(lcfg.get("blocks_move", False)),
                    blocks_vision=bool(lcfg.get("blocks_vision", False)),
                    move_costs=lcfg.get("move_costs"),
                    domain=str(lcfg.get("domain", "ground")),
                )

                grid = lcfg.get("grid") if "grid" in lcfg else lcfg.get("data")
                if isinstance(grid, list):
                    for r, row_vals in enumerate(grid):
                        if r >= rows or not isinstance(row_vals, (list, tuple)):
                            continue
                        for c, val in enumerate(row_vals):
                            if c >= cols:
                                continue
                            tmap.set_tile(lname, r, c, val)

        if default_ts_name is not None and str(default_ts_name) in tmap.tilesets:
            tmap.set_tileset(str(default_ts_name))

        if isinstance(layers_cfg, dict):
            for layer_name, lcfg in layers_cfg.items():
                if not isinstance(lcfg, dict):
                    continue
                ts_ref = lcfg.get("tileset")
                if ts_ref is not None and str(ts_ref) in tmap.tilesets:
                    ts_spec = tmap.tilesets[str(ts_ref)]
                    layer_tiles = ts_spec.get("layers", {}).get(str(layer_name))
                    if isinstance(layer_tiles, dict):
                        tmap.set_layer_tileset(
                            str(layer_name),
                            {int(tid): val for tid, val in layer_tiles.items()},
                        )

        return tmap

    @classmethod
    def reset_layers_and_entities(
        cls,
        world: TileWorld,
        manifest: dict[str, Any],
        *,
        clear_layers: tuple[str, ...] = ("board", "icons"),
    ) -> None:
        """Fast soft-reset of existing map layers and entities without recreating `TileMap`."""
        raw = manifest.get("world", manifest) if isinstance(manifest, dict) else {}
        cfg: dict[str, Any] = dict(raw) if isinstance(raw, dict) else {}

        world.clear(maps=False, entities=True, clear_layers=clear_layers)
        layers_cfg = cfg.get("layers")
        if isinstance(layers_cfg, dict):
            for layer_name in clear_layers:
                grid = layers_cfg.get(layer_name, {}).get("grid")
                if grid is not None and layer_name in world.map.visual_layers:
                    world.map.visual_layers[layer_name].data[:] = grid

        initial_objects = cfg.get("spawn") if "spawn" in cfg else cfg.get("objects")
        cls.spawn(world, initial_objects)

    @classmethod
    def create_entity(
        cls,
        world: TileWorld,  # type: ignore[override]
        spec: dict[str, Any],
        index: int = 0,
    ) -> TileGameObject:
        """Instantiate a `TileGameObject` from a resolved manifest entry."""
        cfg = dict(spec)

        if "team" not in cfg:
            cfg["team"] = "neutral"
        if "map_name" not in cfg and "map" not in cfg:
            cfg["map_name"] = world.active_map_name

        if "assets" not in cfg and isinstance(cfg.get("asset"), str):
            cfg["assets"] = {"idle": cfg["asset"].strip("'\"")}
        if "tint_color" not in cfg and "tint" in cfg:
            raw_tint = cfg["tint"]
            if isinstance(raw_tint, (list, tuple)) and len(raw_tint) == 3:
                cfg["tint_color"] = (*raw_tint, 1.0)
            else:
                cfg["tint_color"] = raw_tint

        tile_size = getattr(world.maps.get(world.active_map_name), "tile_size", 1.0)
        obj = TileObjectBuilder.build(cfg, tile_size=tile_size)

        if obj.team and hasattr(world.teams, "get_team_id"):
            obj.team_id = world.teams.get_team_id(obj.team)

        return obj
