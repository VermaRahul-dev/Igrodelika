"""Declarative builder for `TileGameObject` instances from manifest/prefab dictionaries."""

from __future__ import annotations

from typing import Any

from game_kit.go.builder import GameObjectBuilder
from game_kit.go.components.grid_navigator import GridNavigator
from game_kit.worlds.tile.tile_object import TileGameObject


class TileObjectBuilder:
    """Constructs `TileGameObject` instances and attaches `GridNavigator` when configured."""

    _NAV_KEYS = ("navigable", "use_terrain_cost", "path_algo", "auto_replan", "pass_through_allies")

    @classmethod
    def build(cls, spec: dict[str, Any], **overrides: Any) -> TileGameObject:
        cfg: dict[str, Any] = dict(spec)
        if overrides:
            cfg.update(overrides)

        if cfg.get("is_effect") and "entity_type" not in cfg:
            cfg["entity_type"] = "effect"

        raw_props = cfg.get("props")
        base_kwargs = GameObjectBuilder.parse_base_kwargs(cfg)
        if base_kwargs.get("appearance") is None:
            base_kwargs["appearance"] = GameObjectBuilder.build_appearance_2d(cfg)

        speed = float(cfg.get("move_speed") if cfg.get("move_speed") is not None else cfg.get("speed", 4.0))
        navigator = cls._build_navigator(cfg, speed=speed)

        raw_fp = cfg.get("footprint")
        footprint = (
            (int(raw_fp[0]), int(raw_fp[1]))
            if isinstance(raw_fp, (list, tuple)) and len(raw_fp) >= 2
            else (1, 1)
        )

        raw_solid = cfg.get("solid_cells")
        solid_cells = (
            {(int(c[0]), int(c[1])) for c in raw_solid}
            if isinstance(raw_solid, (list, tuple))
            else None
        )

        obj = TileGameObject(
            **base_kwargs,
            row=float(cfg.get("row", 0.0)),
            col=float(cfg.get("col", 0.0)),
            layer=cfg.get("layer", "objects"),
            tile_size=float(cfg.get("tile_size", 1.0)),
            speed=speed,
            blocks_cell=cfg.get("blocks_cell"),
            pushable=bool(cfg.get("pushable", False)),
            footprint=footprint,
            solid_cells=solid_cells,
            vision_radius=int(cfg.get("vision_radius", 0)),
            map_name=str(cfg.get("map_name") or cfg.get("map") or "main"),
            movement_domain=str(cfg.get("movement_domain", "ground")),
            submerged=bool(cfg.get("submerged", False)),
            show_route=bool(cfg.get("show_route", False)),
            commander_id=cfg.get("commander_id"),
            minion_ids=cfg.get("minion_ids") or [],
            minion_role=cfg.get("minion_role"),
            follow_distance=float(cfg.get("follow_distance", 1.5)),
            navigator=navigator,
        )
        if raw_props:
            obj.props = raw_props
        return obj

    @classmethod
    def _build_navigator(cls, cfg: dict[str, Any], *, speed: float) -> GridNavigator | None:
        if not (cfg.get("navigable", False) or any(k in cfg for k in cls._NAV_KEYS[1:])):
            return None
        return GridNavigator(
            speed=speed,
            auto_replan=bool(cfg.get("auto_replan", True)),
            path_algo=str(cfg.get("path_algo", "astar")),
            path_diagonal=bool(cfg.get("path_diagonal", True)),
            use_terrain_cost=bool(cfg.get("use_terrain_cost", True)),
            allow_unexplored=bool(cfg.get("allow_unexplored", True)),
            use_fog_for_path=bool(cfg.get("use_fog_for_path", True)),
            pass_through_allies=bool(cfg.get("pass_through_allies", False)),
            lookahead=int(cfg.get("lookahead", 2)),
        )
