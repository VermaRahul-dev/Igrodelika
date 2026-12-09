from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

import numpy as np

from game_engine.game_object import DIRTY_POS, GameObject
from math_kit import Collider2D

# entity_type -> default blocks_cell
_TILE_TYPE_DEFAULTS: dict[str, bool] = {
    "unit": False,
    "building": True,
    "resource": True,
    "item": False,
    "decoration": True,
    "effect": False,
}


class TileGameObject(GameObject):
    """Lightweight grid-based entity supporting TileWorld contracts and Sokoban movement."""

    __slots__ = (
        "tile_size",
        "speed",
        "blocks_cell",
        "pushable",
        "footprint",
        "solid_cells",
        "vision_radius",
        "map_name",
        "tile_layer",
        "movement_domain",
        "submerged",
        "show_route",
        "commander_id",
        "minion_ids",
        "minion_role",
        "follow_distance",
        "_is_moving_grid",
        "_target_row",
        "_target_col",
        "_held_dir",
        "_buffered_dir",
        "on_bump",
        "on_push",
    )

    def __init__(
        self,
        row: float = 0.0,
        col: float = 0.0,
        *,
        tile_size: float = 1.0,
        speed: float = 4.0,
        move_speed: float | None = None,
        blocks_cell: bool | None = None,
        pushable: bool = False,
        footprint: tuple[int, int] = (1, 1),
        solid_cells: Iterable[tuple[int, int]] | None = None,
        vision_radius: int = 0,
        map_name: str = "main",
        layer: str | int = "objects",
        movement_domain: str = "ground",
        submerged: bool = False,
        show_route: bool = False,
        commander_id: str | None = None,
        minion_ids: Iterable[str] | None = None,
        minion_role: str | None = None,
        follow_distance: float = 1.5,
        scale: float | tuple[float, float] = 1.0,
        initial_state: str | None = None,
        is_effect: bool = False,
        on_bump: Callable[[TileGameObject, int, int, Any], None] | None = None,
        on_push: Callable[[TileGameObject, TileGameObject, int, int, Any], bool] | None = None,
        **kwargs: Any,
    ) -> None:
        if is_effect and "entity_type" not in kwargs:
            kwargs["entity_type"] = "effect"
        if initial_state is not None and "state" not in kwargs:
            kwargs["state"] = initial_state
        if isinstance(layer, int) and "z_layer" not in kwargs:
            kwargs["z_layer"] = layer

        super().__init__(**kwargs)

        self.tile_size: float = float(tile_size) if tile_size else 1.0
        self.speed: float = float(move_speed if move_speed is not None else speed)
        default_blocks = _TILE_TYPE_DEFAULTS.get(self.entity_type, False)
        self.blocks_cell: bool = default_blocks if blocks_cell is None else bool(blocks_cell)
        self.pushable: bool = bool(pushable)

        self.footprint: tuple[int, int] = (int(footprint[0]), int(footprint[1]))
        self.solid_cells: set[tuple[int, int]] | None = (
            {(int(r), int(c)) for r, c in solid_cells} if solid_cells is not None else None
        )
        self.vision_radius: int = int(vision_radius)
        self.map_name: str = str(map_name)
        self.tile_layer: str = str(layer)
        self.movement_domain: str = str(movement_domain)
        self.submerged: bool = bool(submerged)
        self.show_route: bool = bool(show_route)

        self.commander_id: str | None = commander_id
        self.minion_ids: list[str] = list(minion_ids) if minion_ids else []
        self.minion_role: str | None = minion_role
        self.follow_distance: float = float(follow_distance)

        self.transform.tx = float(col) * self.tile_size
        self.transform.ty = float(row) * self.tile_size
        if isinstance(scale, (tuple, list)):
            self.transform.sx = float(scale[0])
            self.transform.sy = float(scale[1])
        else:
            s = float(scale)
            self.transform.sx = s
            self.transform.sy = s

        self._is_moving_grid: bool = False
        self._target_row: float = float(row)
        self._target_col: float = float(col)
        self._held_dir: tuple[int, int] | None = None
        self._buffered_dir: tuple[int, int] | None = None

        self.on_bump: Callable[[TileGameObject, int, int, Any], None] | None = on_bump
        self.on_push: Callable[[TileGameObject, TileGameObject, int, int, Any], bool] | None = (
            on_push
        )

        if self.collider is None:
            self.collider = Collider2D(
                shape="rect",
                width=self.tile_size * self.footprint[1],
                height=self.tile_size * self.footprint[0],
            )



    # --- Grid coordinates & TileWorld contract ---

    @property
    def row(self) -> float:
        return self.transform.ty / self.tile_size

    @row.setter
    def row(self, value: float) -> None:
        self.transform.ty = float(value) * self.tile_size

    @property
    def col(self) -> float:
        return self.transform.tx / self.tile_size

    @col.setter
    def col(self, value: float) -> None:
        self.transform.tx = float(value) * self.tile_size

    @property
    def cell(self) -> tuple[int, int]:
        return (round(self.row), round(self.col))

    @property
    def is_blocking(self) -> bool:
        return self.blocks_cell and not self.destroyed

    @property
    def occupied_cells(self) -> list[tuple[int, int]]:
        r0, c0 = self.cell
        rows_span, cols_span = self.footprint
        if self.solid_cells is not None:
            return [(r0 + dr, c0 + dc) for dr, dc in self.solid_cells]
        return [
            (r0 + dr, c0 + dc)
            for dr in range(rows_span)
            for dc in range(cols_span)
        ]

    @property
    def depth_row(self) -> float:
        return self.row + max(0, self.footprint[0] - 1)

    @property
    def angle(self) -> float:
        return self.transform.rz

    @angle.setter
    def angle(self, value: float) -> None:
        self.transform.rz = float(value)

    @property
    def center_xy(self) -> tuple[float, float]:
        fp_r, fp_c = self.footprint
        return (self.col + fp_c * 0.5, self.row + fp_r * 0.5)

    @property
    def bounding_radius(self) -> float:
        col = self.collider
        if col is None:
            return 0.5
        if hasattr(col, 'radius'):
            return float(col.radius)
        if hasattr(col, 'half_extents'):
            hx, hy = col.half_extents[0], col.half_extents[1]
            return float((hx * hx + hy * hy) ** 0.5)
        if hasattr(col, 'size'):
            sx, sy = col.size[0], col.size[1]
            return float(max(sx, sy) * 0.5)
        return 0.5
    
    @property
    def scale_x(self) -> float:
        return self.transform.sx

    @scale_x.setter
    def scale_x(self, value: float) -> None:
        self.transform.sx = float(value)

    @property
    def scale_y(self) -> float:
        return self.transform.sy

    @scale_y.setter
    def scale_y(self, value: float) -> None:
        self.transform.sy = float(value)

    @property
    def scale(self) -> float:
        return (self.transform.sx + self.transform.sy) * 0.5

    @scale.setter
    def scale(self, value: float) -> None:
        s = float(value)
        self.transform.sx = s
        self.transform.sy = s

    def teleport(self, row: float, col: float) -> None:
        """Instantly place the object at `(row, col)` and reset grid movement."""
        self.transform.set_pos(float(col) * self.tile_size, float(row) * self.tile_size)
        self._target_row = float(row)
        self._target_col = float(col)
        self._is_moving_grid = False
        self._buffered_dir = None
        self._mark_dirty(DIRTY_POS)

    def get_world_polygon(self) -> np.ndarray:
        """Compute world-space vertices via `Collider2D` and `Transform`."""
        if isinstance(self.collider, Collider2D):
            return self.collider.get_world_polygon(self.transform)
        hw = 0.5 * self.tile_size * self.footprint[1]
        hh = 0.5 * self.tile_size * self.footprint[0]
        cx, cy = self.transform.tx, self.transform.ty
        return np.array(
            [[cx - hw, cy - hh], [cx + hw, cy - hh], [cx + hw, cy + hh], [cx - hw, cy + hh]],
            dtype=np.float32,
        )

    # --- Sokoban / Discrete grid-step mechanics ---

    @property
    def is_moving_grid(self) -> bool:
        return self._is_moving_grid

    def set_held_direction(
        self,
        direction: tuple[int, int] | None,
        context: Any = None,
    ) -> None:
        """Set continuous input direction; releasing lets the entity finish its current tile step."""
        self._held_dir = direction
        if direction is not None:
            if self._is_moving_grid:
                self._buffered_dir = direction
            else:
                self.move_grid_step(direction[0], direction[1], context=context)

    def move_grid_step(self, dr: int, dc: int, context: Any = None) -> bool:
        """Start a discrete step `(dr, dc)` into an adjacent cell if passable or pushable."""
        if dr == 0 and dc == 0:
            return False
        if self._is_moving_grid:
            self._buffered_dir = (dr, dc)
            return False

        cur_r, cur_c = self.cell
        next_r, next_c = cur_r + dr, cur_c + dc

        if not self._can_enter_cell(cur_r, cur_c, next_r, next_c, dr, dc, context):
            if self.on_bump is not None:
                self.on_bump(self, dr, dc, context)
            return False

        self._target_row = float(next_r)
        self._target_col = float(next_c)
        self._is_moving_grid = True
        return True

    def _can_enter_cell(
        self,
        cur_r: int,
        cur_c: int,
        next_r: int,
        next_c: int,
        dr: int,
        dc: int,
        context: Any,
    ) -> bool:
        """Check `TileMapNavigationMixin` step passability and pushable entities."""
        if context is None:
            return True

        tile_map = getattr(context, "map", context)
        world = context if hasattr(context, "entities") else None

        can_step = getattr(tile_map, "can_traverse_step", None)
        if callable(can_step):
            if not can_step(cur_r, cur_c, next_r, next_c, domain=self.movement_domain):
                return False
        else:
            is_passable = getattr(tile_map, "is_passable", None)
            if callable(is_passable) and not is_passable(next_r, next_c, domain=self.movement_domain):
                return False

        if world is not None:
            neighbors = world.entities.at_cell(next_r, next_c)
        elif hasattr(tile_map, "get_objects_at"):
            neighbors = tile_map.get_objects_at(next_r, next_c)
        else:
            neighbors = ()

        for other in neighbors:
            if other is self or other.destroyed or not getattr(other, "blocks_cell", False):
                continue
            if getattr(other, "movement_domain", "ground") != self.movement_domain:
                continue
            if isinstance(other, TileGameObject) and other.pushable:
                if self.on_push is not None and not self.on_push(self, other, dr, dc, context):
                    return False
                if not other.move_grid_step(dr, dc, context=context):
                    return False
            else:
                return False

        return True

    def snap_to_grid(self) -> None:
        """Snap entity coordinates strictly to the nearest integer grid cell."""
        r, c = self.cell
        self._target_row = float(r)
        self._target_col = float(c)
        self.transform.set_pos(self._target_col * self.tile_size, self._target_row * self.tile_size)
        self._is_moving_grid = False
        self._buffered_dir = None

    def step(self, dt: float, world: Any = None) -> None:
        """Advance smooth interpolation toward the target grid cell."""
        if not self._is_moving_grid:
            if self._held_dir is not None:
                self.move_grid_step(self._held_dir[0], self._held_dir[1], context=world)
            return

        target_x = self._target_col * self.tile_size
        target_y = self._target_row * self.tile_size
        max_step = self.speed * self.tile_size * dt

        if self.transform.step_towards_2d(target_x, target_y, max_step):
            self.transform.set_pos(target_x, target_y)
            self._is_moving_grid = False
            next_dir = self._buffered_dir if self._buffered_dir is not None else self._held_dir
            self._buffered_dir = None
            if next_dir is not None:
                self.move_grid_step(next_dir[0], next_dir[1], context=world)


    @classmethod
    def from_spec(cls, spec: dict[str, Any], **overrides: Any) -> TileGameObject:
        """Instantiate a TileGameObject from a prefab/manifest dictionary."""
        cfg: dict[str, Any] = dict(spec)
        if overrides:
            cfg.update(overrides)

        base = GameObject.from_spec(cfg)

        raw_fp = cfg.get("footprint")
        footprint = (
            (int(raw_fp[0]), int(raw_fp[1]))
            if isinstance(raw_fp, (list, tuple)) and len(raw_fp) >= 2
            else (1, 1)
        )
        raw_solid = cfg.get("solid_cells")
        solid_cells = (
            [(int(c[0]), int(c[1])) for c in raw_solid]
            if isinstance(raw_solid, (list, tuple))
            else None
        )

        raw_scale = cfg.get("scale", 1.0)
        init_scale = 1.0 if isinstance(raw_scale, (list, tuple)) else float(raw_scale)

        obj = cls(
            row=float(cfg.get("row", 0.0)),
            col=float(cfg.get("col", 0.0)),
            tile_size=float(cfg.get("tile_size", 1.0)),
            speed=float(cfg.get("speed", 4.0)),
            move_speed=cfg.get("move_speed"),
            blocks_cell=cfg.get("blocks_cell"),
            pushable=bool(cfg.get("pushable", False)),
            footprint=footprint,
            solid_cells=solid_cells,
            vision_radius=int(cfg.get("vision_radius", 0)),
            map_name=str(cfg.get("map_name") or cfg.get("map") or "main"),
            layer=cfg.get("layer", "objects"),
            movement_domain=str(cfg.get("movement_domain", "ground")),
            submerged=bool(cfg.get("submerged", False)),
            show_route=bool(cfg.get("show_route", False)),
            commander_id=cfg.get("commander_id"),
            minion_ids=cfg.get("minion_ids"),
            minion_role=cfg.get("minion_role"),
            follow_distance=float(cfg.get("follow_distance", 1.5)),
            scale=init_scale,
            entity_id=base.entity_id,
            kind=base.kind,
            entity_type=base.entity_type,
            team=base.team,
            team_id=base.team_id,
            tags=base.tags,
            immune_tags=base.immune_tags,
            props=dict(base.props),
            z_layer=base.z_layer,
            selectable=base.selectable,
            group_selectable=base.group_selectable,
            rigid_body=base.rigid_body,
            collider=base.collider,
            state=base.state,
            visuals=base.visuals,
            sounds=base.sounds,
            overlay_layers=base.overlay_layers,
            current_visual=base.current_visual,
            tint_color=base.tint_color,
            visible=base.visible,
            playing=base.playing,
            flip_x=base.flip_x,
            flip_y=base.flip_y,
            lifetime=base.lifetime,
            auto_remove=base.auto_remove,
        )
        obj.transform.rz = base.transform.rz

        if isinstance(raw_scale, (list, tuple)) and len(raw_scale) >= 2:
            obj.scale_x = float(raw_scale[0])
            obj.scale_y = float(raw_scale[1])
        else:
            if "scale_x" in cfg:
                obj.scale_x = float(cfg["scale_x"])
            if "scale_y" in cfg:
                obj.scale_y = float(cfg["scale_y"])

        if base._components:
            for comp in base._components.values():
                obj.add_component(comp)

        nav_keys = ("navigable", "use_terrain_cost", "path_algo", "auto_replan", "pass_through_allies")
        if cfg.get("navigable", False) or any(k in cfg for k in nav_keys[1:]):
            from game_engine.components.grid_navigator import GridNavigator
            obj.add_component(
                GridNavigator(
                    speed=obj.speed,
                    auto_replan=bool(cfg.get("auto_replan", True)),
                    path_algo=str(cfg.get("path_algo", "astar")),
                    path_diagonal=bool(cfg.get("path_diagonal", True)),
                    use_terrain_cost=bool(cfg.get("use_terrain_cost", True)),
                    allow_unexplored=bool(cfg.get("allow_unexplored", True)),
                    use_fog_for_path=bool(cfg.get("use_fog_for_path", True)),
                    pass_through_allies=bool(cfg.get("pass_through_allies", False)),
                    lookahead=int(cfg.get("lookahead", 2)),
                )
            )

        return obj
