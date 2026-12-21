from __future__ import annotations

from collections.abc import Callable
from dataclasses import InitVar, dataclass, field
from typing import Any

import numpy as np

from game_kit.go.game_object import DIRTY_POS, GameObject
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


@dataclass(slots=True, kw_only=True)
class TileGameObject(GameObject):
    """Lightweight grid-based entity supporting TileWorld contracts and Sokoban movement."""

    # --- Init-only helpers ---
    row: InitVar[float] = 0.0
    col: InitVar[float] = 0.0
    layer: InitVar[str | int] = "objects"

    # --- Grid & Movement configuration ---
    tile_size: float = 1.0
    speed: float = 4.0
    blocks_cell: bool | None = None
    pushable: bool = False
    footprint: tuple[int, int] = (1, 1)
    solid_cells: set[tuple[int, int]] | None = None
    vision_radius: int = 0
    map_name: str = "main"
    tile_layer: str = "objects"
    movement_domain: str = "ground"
    submerged: bool = False
    show_route: bool = False

    # --- Squad / AI hierarchy ---
    commander_id: str | None = None
    minion_ids: list[str] = field(default_factory=list)
    minion_role: str | None = None
    follow_distance: float = 1.5

    # --- Direct Navigation Subsystem ---
    navigator: Any = None

    # --- Callbacks ---
    on_bump: Callable[[TileGameObject, int, int, Any], None] | None = None
    on_push: Callable[[TileGameObject, TileGameObject, int, int, Any], bool] | None = None

    # --- Internal grid movement state ---
    _is_moving_grid: bool = field(default=False, init=False, repr=False)
    _target_row: float = field(default=0.0, init=False, repr=False)
    _target_col: float = field(default=0.0, init=False, repr=False)
    _held_dir: tuple[int, int] | None = field(default=None, init=False, repr=False)
    _buffered_dir: tuple[int, int] | None = field(default=None, init=False, repr=False)

    def __post_init__(self, row: float, col: float, layer: str | int) -> None:
        if isinstance(layer, int) and self.z_layer is None:
            self.z_layer = layer
        self.tile_layer = str(layer)

        GameObject.__post_init__(self)

        self.tile_size = float(self.tile_size) if self.tile_size else 1.0
        self.speed = float(self.speed)
        if self.blocks_cell is None:
            self.blocks_cell = _TILE_TYPE_DEFAULTS.get(self.entity_type, False)

        self.footprint = (int(self.footprint[0]), int(self.footprint[1]))
        if self.solid_cells is not None:
            self.solid_cells = {(int(r), int(c)) for r, c in self.solid_cells}
        self.minion_ids = list(self.minion_ids) if self.minion_ids else []

        if row != 0.0 or col != 0.0:
            self.transform.set_pos(float(col) * self.tile_size, float(row) * self.tile_size)
            if self.transform_start is not None:
                self.transform_start.set_pos(self.transform.tx, self.transform.ty, self.transform.tz)

        self._target_row = self.row
        self._target_col = self.col

        if self.collider is None:
            self.collider = Collider2D(
                shape="rect",
                width=self.tile_size * self.footprint[1],
                height=self.tile_size * self.footprint[0],
            )

        if self.navigator is not None and hasattr(self.navigator, "on_attach"):
            self.navigator.on_attach(self)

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
        return bool(self.blocks_cell) and not self.destroyed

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
    def center_xy(self) -> tuple[float, float]:
        fp_r, fp_c = self.footprint
        return (self.col + fp_c * 0.5, self.row + fp_r * 0.5)

    @property
    def bounding_radius(self) -> float:
        col = self.collider
        if col is None:
            return 0.5
        if hasattr(col, "radius"):
            return float(col.radius)
        if hasattr(col, "half_extents"):
            hx, hy = col.half_extents[0], col.half_extents[1]
            return float((hx * hx + hy * hy) ** 0.5)
        if hasattr(col, "size"):
            sx, sy = col.size[0], col.size[1]
            return float(max(sx, sy) * 0.5)
        return 0.5

    def teleport(self, row: float, col: float) -> None:
        """Instantly place the object at `(row, col)` and reset grid movement."""
        self.transform.set_pos(float(col) * self.tile_size, float(row) * self.tile_size)
        self._target_row = float(row)
        self._target_col = float(col)
        self._is_moving_grid = False
        self._buffered_dir = None
        if self.facing is not None and hasattr(self.facing, "on_attach"):
            self.facing.on_attach(self)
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

    def update(self, dt: float, world: Any = None) -> None:
        if self.destroyed:
            return
        if self.navigator is not None:
            self.navigator.update(self, dt, world)
        GameObject.update(self, dt, world)

