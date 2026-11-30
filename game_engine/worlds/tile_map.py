"""
TileMap — Platform-agnostic multi-layer 2D grid world model.

Architecture & Layer Composition
================================
A `TileMap` represents a `rows x cols` grid composed of ordered, named data layers
(e.g., `'terrain'`, `'water'`, `'trees'`, `'items'`, `'highlights'`). Layers are
sorted by `(z_index, insertion_order)` for rendering and evaluated from bottom to top:

1. Traversal Cost Rules (`move_costs` & `blocks_move`):
   - Each layer may define per-tile traversal costs via a mapping (`{'road': 0.5, 'swamp': 3.0}`),
     a callable `fn(tile_value) -> float`, a scalar multiplier, or `blocks_move=True`
     (which treats any truthy/non-default tile as `math.inf` — impassable).
   - Layers without explicit `move_costs` (such as visual overlays or decorations) do not
     override the cost established by underlying terrain layers.
   - When multiple layers contribute costs to the same cell, any `math.inf` makes the cell
     impassable; otherwise the highest contributing cost wins (defaulting to `1.0`).

2. Vision Occlusion (`blocks_vision`):
   - Decoupled from movement blocking: e.g., water or low fences can set
     `blocks_move=True, blocks_vision=False` (impassable, yet transparent to Line of Sight),
     while dense smoke or foliage can block sight without blocking movement.

3. Dynamic Layer Lifecycle (`add_layer`, `remove_layer`, `z_index`, `visible`):
   - Layers can be registered up front or added/removed dynamically at runtime
     (e.g., spell clouds, tactical movement highlights).
   - Calling `set_cell`, `set_cells`, `clear_layer`, or `remove_layer` incrementally
     recomputes the cached movement cost and vision-blocking flags, keeping pathfinding
     and raycasting queries O(1) per cell.

4. World Object Registry & Spatial Occupancy (`add_object`, `remove_object`):
   - `TileMap` tracks active `GameObject` instances by `entity_id` and maintains an
     O(1) spatial index (`_occupied_cells`) for entities with `blocks_cell=True`.
   - `tick(dt)` advances all registered objects and triggers incremental Fog of War
     recomputation only for teams whose observers moved or changed.

5. Per-Team Fog of War & Diff Reporting (`update_fog`, `get_fog`):
   - Each team maintains its own `rows x cols` visibility grid:
     - `0` (`FOG_UNEXPLORED`): never seen; hidden in shadow.
     - `1` (`FOG_EXPLORED`)  : previously discovered; terrain/structures remain known, dimmed.
     - `2` (`FOG_VISIBLE`)   : actively within Line of Sight of at least one team observer.
   - `update_fog(sources, team=...)` casts integer Bresenham rays (`has_line_of_sight`)
     and returns `(changed_cells, newly_revealed_impassable_cells)` for O(changed) UI updates.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import TYPE_CHECKING, Any, Callable, Iterable

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None  # type: ignore[assignment]

if TYPE_CHECKING:
    from .tile_game_object import TileGameObject


@dataclass(slots=True)
class MapLayerSpec:
    """Configuration and storage for a single named layer on `TileMap`."""

    name: str
    kind: str = 'tile'  # 'tile' | 'object'
    default: Any = 0
    z_index: int = 0
    visible: bool = True
    blocks_move: bool = False
    blocks_vision: bool = False
    auto_clean: bool = False
    move_costs: dict[Any, float] | Callable[[Any], float] | float | None = None
    data: Any = None  # 2D grid for 'tile' layers, None for 'object' layers


def has_line_of_sight(
    blocks_sight_fn: Callable[[int, int], bool],
    r0: int,
    c0: int,
    r1: int,
    c1: int,
) -> bool:
    """Bresenham integer raycast: returns True if no opaque cell blocks the ray before (r1, c1)."""
    dr = abs(r1 - r0)
    dc = abs(c1 - c0)
    sr = 1 if r0 < r1 else -1
    sc = 1 if c0 < c1 else -1
    err = dr - dc

    r, c = r0, c0
    while True:
        if (r, c) == (r1, c1):
            return True
        if (r, c) != (r0, c0) and blocks_sight_fn(r, c):
            return False

        e2 = 2 * err
        if e2 > -dc:
            err -= dc
            r += sr
        if e2 < dr:
            err += dr
            c += sc

class TileMap:
    """Multi-layer 2D tile grid with per-team Fog of War and world entity registry."""

    FOG_UNEXPLORED = 0
    FOG_EXPLORED = 1
    FOG_VISIBLE = 2
    DEFAULT_TEAM = 'neutral'

    def __init__(self, rows: int, cols: int, use_numpy: bool = True):
        self._rows = max(0, int(rows))
        self._cols = max(0, int(cols))
        self._use_np = bool(use_numpy and np is not None)

        self._layers: dict[str, MapLayerSpec] = {}
        self._layer_order: list[str] = []
        self.visual_version: int = 0

        # Composite caches for O(1) pathfinding & raycasting queries
        self._move_cost_cache = self._alloc_grid(1.0, dtype=float)
        self._vision_block_cache = self._alloc_grid(False, dtype=bool)

        # World GameObject registry & spatial occupancy
        self._objects: dict[str, TileGameObject] = {}
        self._occupied_cells: dict[tuple[int, int], set[str]] = {}

        # Per-team Fog of War grids & dirty flags
        self._team_fogs: dict[str, Any] = {}
        self._team_visible: dict[str, set[tuple[int, int]]] = {}
        self._dirty_fog_teams: set[str] = set()
        self.register_team(self.DEFAULT_TEAM)

    @property
    def rows(self) -> int:
        return self._rows

    @property
    def cols(self) -> int:
        return self._cols

    @property
    def layer_names(self) -> tuple[str, ...]:
        """Layer names ordered by `(z_index, insertion_order)`."""
        return tuple(self._layer_order)

    @property
    def visible_layer_names(self) -> tuple[str, ...]:
        """Visible layer names ordered by `(z_index, insertion_order)`."""
        return tuple(k for k in self._layer_order if self._layers[k].visible)

    def fog_grid(self, team: str = DEFAULT_TEAM) -> Any:
        """2D grid (`0 | 1 | 2`) for `team`, compatible with pathfinders."""
        self.register_team(team)
        return self._team_fogs[team]

    def _alloc_grid(self, fill_value: Any, dtype: Any = object) -> Any:
        if self._use_np:
            if dtype is object or not isinstance(fill_value, (int, float, bool)):
                arr = np.empty((self._rows, self._cols), dtype=object)
                arr.fill(fill_value)
                return arr
            return np.full((self._rows, self._cols), fill_value, dtype=dtype)
        return [[fill_value for _ in range(self._cols)] for _ in range(self._rows)]

    def _get_raw(self, grid: Any, r: int, c: int) -> Any:
        return grid[r, c] if self._use_np else grid[r][c]

    def _set_raw(self, grid: Any, r: int, c: int, val: Any) -> None:
        if self._use_np:
            grid[r, c] = val
        else:
            grid[r][c] = val

    def in_bounds(self, row: int, col: int) -> bool:
        return 0 <= row < self._rows and 0 <= col < self._cols

    def _sort_layers(self) -> None:
        self._layer_order.sort(key=lambda name: self._layers[name].z_index)

    # ------------------------------------------------------------------ #
    #  Dynamic Layer Management
    # ------------------------------------------------------------------ #

    def add_layer(
        self,
        name: str,
        *,
        kind: str = 'tile',
        default: Any = 0,
        z_index: int = 0,
        visible: bool = True,
        blocks_move: bool = False,
        blocks_vision: bool = False,
        auto_clean: bool = False,
        move_costs: dict[Any, float] | Callable[[Any], float] | float | None = None,
        dtype: Any = object,
    ) -> None:
        """Register a named `'tile'` or `'object'` layer (sorted by `z_index`)."""
        key = str(name).strip()
        if not key:
            raise ValueError("Layer name cannot be empty.")
        if key in self._layers:
            raise ValueError(f"Layer {key!r} is already registered.")

        layer_kind = str(kind).strip().lower()
        if layer_kind not in ('tile', 'object'):
            raise ValueError(f"Unsupported layer kind {kind!r}. Expected 'tile' or 'object'.")

        is_tile = layer_kind == 'tile'
        spec = MapLayerSpec(
            name=key,
            kind=layer_kind,
            default=default,
            z_index=int(z_index),
            visible=bool(visible),
            blocks_move=bool(blocks_move) if is_tile else False,
            blocks_vision=bool(blocks_vision) if is_tile else False,
            auto_clean=bool(auto_clean),
            move_costs=move_costs if is_tile else None,
            data=self._alloc_grid(default, dtype=dtype) if is_tile else None,
        )
        self._layers[key] = spec
        self._layer_order.append(key)
        self._sort_layers()
        if is_tile:
            self._rebuild_caches()

    def remove_layer(self, name: str) -> bool:
        """Remove a registered layer at runtime and recompute caches."""
        if name not in self._layers:
            return False
        del self._layers[name]
        self._layer_order.remove(name)
        self._rebuild_caches()
        return True

    def set_layer_visible(self, name: str, visible: bool) -> bool:
        spec = self._layers[name]
        val = bool(visible)
        if spec.visible != val:
            spec.visible = val
            return True
        return False

    def set_layer_z_index(self, name: str, z_index: int) -> None:
        self._layers[name].z_index = int(z_index)
        self._sort_layers()

    def get_cell(self, layer: str, row: int, col: int) -> Any:
        spec = self._layers[layer]
        return self._get_raw(spec.data, row, col)

    def set_cell(self, layer: str, row: int, col: int, value: Any) -> bool:
        """Set a single cell in `layer`. Returns True if the value actually changed."""
        if not self.in_bounds(row, col):
            return False
        spec = self._layers[layer]
        old = self._get_raw(spec.data, row, col)
        if old == value:
            return False
        self._set_raw(spec.data, row, col, value)
        self._recompute_cell_caches(row, col)
        return True

    def set_cells(
        self,
        layer: str,
        cells: Iterable[tuple[int, int]] | dict[tuple[int, int], Any],
        value: Any = 1,
    ) -> set[tuple[int, int]]:
        """Bulk-update cells in `layer`. Returns the set of `(row, col)` whose values changed."""
        spec = self._layers[layer]
        changed: set[tuple[int, int]] = set()

        if isinstance(cells, dict):
            items = cells.items()
        else:
            items = ((coord, value) for coord in cells)

        for (r, c), new_val in items:
            if not self.in_bounds(r, c):
                continue
            if self._get_raw(spec.data, r, c) != new_val:
                self._set_raw(spec.data, r, c, new_val)
                self._recompute_cell_caches(r, c)
                changed.add((int(r), int(c)))

        return changed

    def clear_layer(self, layer: str) -> set[tuple[int, int]]:
        """Reset all cells in `layer` back to its `default`. Returns changed coordinates."""
        spec = self._layers[layer]
        default = spec.default
        changed: set[tuple[int, int]] = set()

        for r in range(self._rows):
            for c in range(self._cols):
                if self._get_raw(spec.data, r, c) != default:
                    self._set_raw(spec.data, r, c, default)
                    self._recompute_cell_caches(r, c)
                    changed.add((r, c))

        return changed

    def _eval_layer_move_cost(self, spec: MapLayerSpec, val: Any) -> float | None:
        if spec.blocks_move and val not in (None, False, 0, ''):
            return math.inf

        mc = spec.move_costs
        if mc is None:
            return None
        if callable(mc):
            return float(mc(val))
        if isinstance(mc, dict):
            return float(mc[val]) if val in mc else None
        return float(mc) if val not in (None, False, 0, '') else None

    def _eval_layer_blocks_vision(self, spec: MapLayerSpec, val: Any) -> bool:
        if not spec.blocks_vision:
            return False
        return val not in (None, False, 0, '')

    def _recompute_cell_caches(self, r: int, c: int) -> None:
        total_cost: float | None = None
        blocked_sight = False

        for name in self._layer_order:
            spec = self._layers[name]
            if spec.kind != 'tile':
                continue
            val = self._get_raw(spec.data, r, c)
            c_cost = self._eval_layer_move_cost(spec, val)
            if c_cost is not None:
                if math.isinf(c_cost):
                    total_cost = math.inf
                elif total_cost is None:
                    total_cost = c_cost
                elif not math.isinf(total_cost):
                    total_cost = max(total_cost, c_cost)

            if self._eval_layer_blocks_vision(spec, val):
                blocked_sight = True

        self._set_raw(self._move_cost_cache, r, c, 1.0 if total_cost is None else total_cost)
        self._set_raw(self._vision_block_cache, r, c, blocked_sight)

    def _rebuild_caches(self) -> None:
        for r in range(self._rows):
            for c in range(self._cols):
                self._recompute_cell_caches(r, c)

    # ------------------------------------------------------------------ #
    #  PathfindingGridA, Occupancy & Line of Sight Queries
    # ------------------------------------------------------------------ #

    def get_move_cost(
        self,
        row: int,
        col: int,
        ignore_entity_id: str | None = None,
        ignore_objects: bool = False,
    ) -> float:
        """Return terrain move cost, or `math.inf` if blocked by terrain or another blocking object."""
        if not self.in_bounds(row, col):
            return math.inf
        if not ignore_objects:
            occupants = self._occupied_cells.get((row, col))
            if occupants:
                if ignore_entity_id is None or any(eid != ignore_entity_id for eid in occupants):
                    return math.inf
        return float(self._get_raw(self._move_cost_cache, row, col))

    def is_passable(
        self,
        row: int,
        col: int,
        ignore_entity_id: str | None = None,
        ignore_objects: bool = False,
    ) -> bool:
        return self.in_bounds(row, col) and not math.isinf(
            self.get_move_cost(
                row,
                col,
                ignore_entity_id=ignore_entity_id,
                ignore_objects=ignore_objects,
            )
        )

    

    def blocks_sight(self, row: int, col: int) -> bool:
        if not self.in_bounds(row, col):
            return True
        return bool(self._get_raw(self._vision_block_cache, row, col))

    def has_los(self, r0: int, c0: int, r1: int, c1: int) -> bool:
        return has_line_of_sight(self.blocks_sight, r0, c0, r1, c1)

    # ------------------------------------------------------------------ #
    #  World GameObject Registry & Spatial Occupancy
    # ------------------------------------------------------------------ #

    @property
    def objects(self) -> dict[str, TileGameObject]:
        return self._objects

    def add_object(self, obj: TileGameObject, layer: str = '') -> None:
        """Register an entity on the map, optionally binding it to a named object layer."""
        target_layer = str(layer or getattr(obj, 'layer', ''))
        if target_layer:
            obj.layer = target_layer
            spec = self._layers.get(target_layer)
            if spec is not None and spec.kind == 'object':
                obj.z_layer = spec.z_index

        self.register_team(obj.team)
        self._objects[obj.entity_id] = obj
        cell = obj.cell
        if obj.blocks_cell:
            self._occupied_cells.setdefault(cell, set()).add(obj.entity_id)
        if obj.vision_radius > 0:
            self._dirty_fog_teams.add(obj.team)

    def remove_object(self, entity_id: str) -> TileGameObject | None:
        """Unregister a `GameObject` by ID and clean up its cell occupancy."""
        obj = self._objects.pop(entity_id, None)
        if obj is not None:
            occ = self._occupied_cells.get(obj.cell)
            if occ:
                occ.discard(entity_id)
                if not occ:
                    self._occupied_cells.pop(obj.cell, None)
            if obj.vision_radius > 0:
                self._dirty_fog_teams.add(obj.team)
        return obj

    def clear_objects(
        self,
        *,
        team: str | None = None,
        kind: str | None = None,
        cells: Iterable[tuple[int, int]] | None = None,
    ) -> list[TileGameObject]:
        """Remove all objects (or those matching `team`, `kind`, or `cells`) and return them."""
        cell_set = set(cells) if cells is not None else None
        to_remove: list[str] = []

        for eid, obj in self._objects.items():
            if team is not None and obj.team != team:
                continue
            if kind is not None and obj.kind != kind:
                continue
            if cell_set is not None and obj.cell not in cell_set:
                continue
            to_remove.append(eid)

        removed: list[TileGameObject] = []
        for eid in to_remove:
            obj = self.remove_object(eid)
            if obj is not None:
                removed.append(obj)
        return removed

    def clean(self) -> list[str]:
        """Remove finished effects and completed objects belonging to `auto_clean` layers."""
        to_remove = [
            eid for eid, obj in self._objects.items()
            if self.is_auto_clean_object(obj) and not obj.playing
        ]
        for eid in to_remove:
            self.remove_object(eid)
        return to_remove

    def is_auto_clean_object(self, obj: TileGameObject) -> bool:
        """Return True if `obj` should be automatically removed when its animation finishes."""
        if obj.is_effect:
            return True
        spec = self._layers.get(getattr(obj, 'layer', ''))
        return bool(spec is not None and spec.kind == 'object' and spec.auto_clean)
    
    def get_object(self, entity_id: str) -> TileGameObject | None:
        return self._objects.get(entity_id)

    def get_objects_at(self, row: int, col: int) -> list[TileGameObject]:
        """Return all registered objects whose current integer cell matches `(row, col)`."""
        target = (int(row), int(col))
        return [obj for obj in self._objects.values() if obj.cell == target]

    def _on_object_cell_changed(
        self,
        obj: TileGameObject,
        old_cell: tuple[int, int],
        new_cell: tuple[int, int],
    ) -> None:
        if obj.blocks_cell:
            old_occ = self._occupied_cells.get(old_cell)
            if old_occ:
                old_occ.discard(obj.entity_id)
                if not old_occ:
                    self._occupied_cells.pop(old_cell, None)
            self._occupied_cells.setdefault(new_cell, set()).add(obj.entity_id)

        if obj.vision_radius > 0:
            self._dirty_fog_teams.add(obj.team)

    # ------------------------------------------------------------------ #
    #  Per-Team Fog of War & Simulation Tick
    # ------------------------------------------------------------------ #

    def register_team(self, team: str) -> None:
        """Ensure an independent Fog of War grid exists for `team`."""
        key = str(team)
        if key not in self._team_fogs:
            self._team_fogs[key] = self._alloc_grid(self.FOG_UNEXPLORED, dtype=int)
            self._team_visible[key] = set()

    def get_fog(self, row: int, col: int, team: str = DEFAULT_TEAM) -> int:
        grid = self._team_fogs.get(team)
        if grid is None:
            return self.FOG_UNEXPLORED
        return int(self._get_raw(grid, row, col))

    def reset_fog(self, state: int = FOG_UNEXPLORED, team: str | None = None) -> None:
        """Reset Fog of War for a specific `team` (or all teams if `team=None`)."""
        targets = [team] if team is not None else list(self._team_fogs.keys())
        for t in targets:
            self.register_team(t)
            self._team_visible[t].clear()
            grid = self._team_fogs[t]
            if self._use_np:
                grid.fill(int(state))
            else:
                for r in range(self._rows):
                    for c in range(self._cols):
                        grid[r][c] = int(state)

    def update_fog(
        self,
        sources: Iterable[tuple[int, int, int]],
        team: str = DEFAULT_TEAM,
    ) -> tuple[set[tuple[int, int]], set[tuple[int, int]]]:
        """Recompute Fog of War for `team` from `(row, col, radius)` vision sources.

        Returns `(changed_cells, newly_revealed_impassable_cells)`.
        """
        self.register_team(team)
        fog = self._team_fogs[team]
        prev_visible = self._team_visible[team]
        new_visible: set[tuple[int, int]] = set()

        for sr, sc, radius in sources:
            rad = max(0, int(radius))
            r_sq = rad * rad
            r_min = max(0, int(sr) - rad)
            r_max = min(self._rows - 1, int(sr) + rad)
            c_min = max(0, int(sc) - rad)
            c_max = min(self._cols - 1, int(sc) + rad)

            for r in range(r_min, r_max + 1):
                for c in range(c_min, c_max + 1):
                    if (r - sr) ** 2 + (c - sc) ** 2 <= r_sq:
                        if has_line_of_sight(self.blocks_sight, int(sr), int(sc), r, c):
                            new_visible.add((r, c))

        changed: set[tuple[int, int]] = set()
        newly_revealed_walls: set[tuple[int, int]] = set()

        for r, c in prev_visible - new_visible:
            if self._get_raw(fog, r, c) == self.FOG_VISIBLE:
                self._set_raw(fog, r, c, self.FOG_EXPLORED)
                changed.add((r, c))

        for r, c in new_visible:
            prev = int(self._get_raw(fog, r, c))
            if prev != self.FOG_VISIBLE:
                self._set_raw(fog, r, c, self.FOG_VISIBLE)
                changed.add((r, c))
                if prev == self.FOG_UNEXPLORED and math.isinf(self.get_move_cost(r, c)):
                    newly_revealed_walls.add((r, c))

        self._team_visible[team] = new_visible
        return changed, newly_revealed_walls

    def tick(self, dt: float) -> dict[str, tuple[set[tuple[int, int]], set[tuple[int, int]]]]:
        """Advance all registered `GameObject` instances and recompute dirty team fogs."""
        self.clean()
        for obj in list(self._objects.values()):
            obj.step(dt, tile_map=self)

        fog_diffs: dict[str, tuple[set[tuple[int, int]], set[tuple[int, int]]]] = {}
        if self._dirty_fog_teams:
            dirty_teams = list(self._dirty_fog_teams)
            self._dirty_fog_teams.clear()
            for team in dirty_teams:
                sources = [
                    (*o.cell,  o.vision_radius)
                    for o in self._objects.values()
                    if o.team == team and o.vision_radius > 0
                ]
                fog_diffs[team] = self.update_fog(sources, team=team)

        return fog_diffs


    # ------------------------------------------------------------------ #
    #  Lazy Built-in Pathfinding (zero overhead for non-pathfinding games)
    # ------------------------------------------------------------------ #

    def find_path(
        self,
        start: tuple[int, int],
        goal: tuple[int, int],
        *,
        algo: str = 'astar',
        diagonal: bool = True,
        allow_corner_cutting: bool = False,
        team: str | None = None,
        allow_unexplored: bool = True,
        fallback_nearest: bool | None = None,
        track_visited: bool = False,
        min_step_cost: float = 0.5,
    ):
        """Compute path on this `TileMap` using lazy-imported pathfinder."""
        from game_engine.worlds.tile.pathfinding import (
            AStarPathfinder,
            BFSPathfinder,
            DijkstraPathfinder,
            GreedyPathfinder,
        )

        key = str(algo).strip().lower()
        fb = allow_unexplored if fallback_nearest is None else bool(fallback_nearest)
        kwargs = dict(
            diagonal=bool(diagonal),
            allow_corner_cutting=bool(allow_corner_cutting),
            allow_unexplored=bool(allow_unexplored),
            fallback_nearest=fb,
            track_visited=bool(track_visited),
        )
        if key == 'dijkstra':
            finder = DijkstraPathfinder(**kwargs)
        elif key == 'bfs':
            finder = BFSPathfinder(**kwargs)
        elif key == 'greedy':
            finder = GreedyPathfinder(**kwargs)
        else:
            finder = AStarPathfinder(**kwargs)

        fog = self.fog_grid(team=team) if team is not None else None
        return finder.find_path(
            self,
            start,
            goal,
            fog=fog,
            min_step_cost=float(min_step_cost),
        )


__all__ = [
    "MapLayerSpec",
    "has_line_of_sight",
    "TileMap",
]
