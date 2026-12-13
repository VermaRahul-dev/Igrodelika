from __future__ import annotations

from collections.abc import Callable, Iterable
import math
from typing import Any

from .path_follower import PathFollower


class GridNavigator(PathFollower):
    """Tile-grid pathfinding and movement controller built on top of PathFollower."""

    __slots__ = (
        "goal_cell",
        "auto_replan",
        "path_algo",
        "path_diagonal",
        "use_terrain_cost",
        "allow_unexplored",
        "use_fog_for_path",
        "pass_through_allies",
        "lookahead",
        "on_cell_enter",
        "on_replan",
        "_last_cell",
    )

    def __init__(
        self,
        speed: float = 4.0,
        *,
        auto_replan: bool = True,
        path_algo: str = "astar",
        path_diagonal: bool = True,
        use_terrain_cost: bool = True,
        allow_unexplored: bool = True,
        use_fog_for_path: bool = True,
        pass_through_allies: bool = False,
        lookahead: int = 2,
        on_arrive: Callable[[Any], None] | None = None,
        on_cell_enter: Callable[[Any, int, int], None] | None = None,
        on_replan: Callable[[Any, Any], None] | None = None,
    ) -> None:
        super().__init__(speed=speed, on_arrive=on_arrive)
        self.goal_cell: tuple[int, int] | None = None
        self.auto_replan: bool = bool(auto_replan)
        self.path_algo: str = str(path_algo)
        self.path_diagonal: bool = bool(path_diagonal)
        self.use_terrain_cost: bool = bool(use_terrain_cost)
        self.allow_unexplored: bool = bool(allow_unexplored)
        self.use_fog_for_path: bool = bool(use_fog_for_path)
        self.pass_through_allies: bool = bool(pass_through_allies)
        self.lookahead: int = max(1, int(lookahead))
        self.on_cell_enter: Callable[[Any, int, int], None] | None = on_cell_enter
        self.on_replan: Callable[[Any, Any], None] | None = on_replan
        self._last_cell: tuple[int, int] | None = None

    def on_attach(self, owner: Any) -> None:
        self._last_cell = self._owner_cell(owner)

    @staticmethod
    def _owner_cell(owner: Any) -> tuple[int, int]:
        if hasattr(owner, "cell"):
            return owner.cell
        tile_size = getattr(owner, "tile_size", 1.0) or 1.0
        return (round(owner.transform.ty / tile_size), round(owner.transform.tx / tile_size))

    @staticmethod
    def _unpack_context(context: Any) -> tuple[Any, Any]:
        if context is None:
            return None, None
        tile_map = getattr(context, "map", context)
        world = context if hasattr(context, "entities") else None
        return world, tile_map

    def move_along_cells(
        self,
        owner: Any,
        cells: Iterable[tuple[float, float]],
        *,
        on_arrive: Callable[[Any], None] | None = None,
        goal_cell: tuple[int, int] | None = None,
    ) -> None:
        """Convert `(row, col)` cells to world `(x, y)` waypoints and start movement."""
        tile_size = getattr(owner, "tile_size", 1.0)
        cell_list = [(float(r), float(c)) for r, c in cells]
        self.set_path(
            [(c * tile_size, r * tile_size) for r, c in cell_list],
            on_arrive=on_arrive,
        )
        if goal_cell is not None:
            self.goal_cell = (int(goal_cell[0]), int(goal_cell[1]))
        elif cell_list:
            lr, lc = cell_list[-1]
            self.goal_cell = (int(round(lr)), int(round(lc)))
        else:
            self.goal_cell = None

    def move_to_cell(
        self,
        owner: Any,
        goal_cell: tuple[int, int],
        context: Any,
        *,
        on_arrive: Callable[[Any], None] | None = None,
    ) -> bool:
        """Plan a path to `goal_cell` on `TileWorld` or `TileMap` and start moving."""
        self.goal_cell = (int(goal_cell[0]), int(goal_cell[1]))
        if on_arrive is not None:
            self.on_arrive = on_arrive
        return self.replan(owner, context)

    def stop(self) -> None:
        """Stop navigation and clear both waypoints and target goal cell."""
        self.clear()
        self.goal_cell = None
        self.on_arrive = None

    def get_effective_speed(self, owner: Any, world: Any) -> float:
        tile_size = getattr(owner, "tile_size", 1.0)
        base_speed = self.speed * tile_size
        _, tile_map = self._unpack_context(world)
        if not self.use_terrain_cost or tile_map is None:
            return base_speed

        cr, cc = self._owner_cell(owner)
        if hasattr(tile_map, "in_bounds") and tile_map.in_bounds(cr, cc):
            domain = getattr(owner, "movement_domain", "ground")
            cost = tile_map.get_move_cost(cr, cc, domain=domain)
            if cost > 0.0 and not math.isinf(cost):
                return base_speed / cost
        return base_speed


    def _is_path_blocked(self, owner: Any, world: Any, tile_map: Any) -> bool:
        if not self.waypoints or tile_map is None:
            return False

        tile_size = getattr(owner, "tile_size", 1.0) or 1.0
        domain = getattr(owner, "movement_domain", "ground")

        for wx, wy in self.waypoints:
            rr, cc = round(wy / tile_size), round(wx / tile_size)
            if hasattr(tile_map, "get_move_cost"):
                cost = tile_map.get_move_cost(rr, cc, domain=domain)
                if math.isinf(cost) or cost <= 0.0:
                    return True
            elif hasattr(tile_map, "is_passable"):
                if not tile_map.is_passable(rr, cc, ignore_objects=True):
                    return True

        cur_cell = self._owner_cell(owner)
        for wx, wy in self.waypoints[: self.lookahead]:
            cell = (int(round(wy / tile_size)), int(round(wx / tile_size)))
            if cell == cur_cell:
                continue

            if world is not None:
                neighbors = world.entities.at_cell(*cell)
            elif hasattr(tile_map, "get_objects_at"):
                neighbors = tile_map.get_objects_at(*cell)
            else:
                neighbors = ()

            for other in neighbors:
                if other is owner or not getattr(other, "blocks_cell", False):
                    continue
                if getattr(other, "movement_domain", "ground") != domain:
                    continue
                if self.pass_through_allies and other.team == owner.team:
                    continue
                nav = other.get_component(GridNavigator) if hasattr(other, "get_component") else None
                if nav is not None and nav.is_moving:
                    continue
                if getattr(other, "is_moving_grid", False):
                    continue
                return True

        return False

    def replan(self, owner: Any, context: Any) -> bool:
        """Recompute route to `goal_cell` on `TileWorld` or `TileMap`."""
        world, tile_map = self._unpack_context(context)
        if self.goal_cell is None or (world is None and tile_map is None):
            return False

        cur_cell = self._owner_cell(owner)
        if cur_cell == self.goal_cell:
            self.waypoints.clear()
            self.goal_cell = None
            return False

        if world is not None and getattr(world, 'pathfinder', None) is not None:
            res = world.query_path(
                cur_cell,
                self.goal_cell,
                ignore_entity_id=owner.entity_id,
            )
        else:
            find_fn = getattr(tile_map, 'find_path', None)
            if not callable(find_fn):
                return False
            res = find_fn(
                cur_cell,
                self.goal_cell,
                algo=self.path_algo,
                diagonal=self.path_diagonal,
                team=owner.team if self.use_fog_for_path else None,
                allow_unexplored=self.allow_unexplored,
            )

        if callable(self.on_replan):
            self.on_replan(owner, res)

        if res.found:
            tile_size = getattr(owner, "tile_size", 1.0)
            self.waypoints = [
                (float(c) * tile_size, float(r) * tile_size)
                for r, c in res.path
            ]
            return True

        cb = self.on_arrive
        self.stop()
        if callable(cb):
            cb(owner)
        return False


    def update(self, owner: Any, dt: float, world: Any = None) -> None:
        if not self.waypoints or dt <= 0.0:
            return

        w, tile_map = self._unpack_context(world)
        if self.auto_replan and (w is not None or tile_map is not None):
            if self._is_path_blocked(owner, w, tile_map):
                if not self.replan(owner, world):
                    return

        super().update(owner, dt, world)

        new_cell = self._owner_cell(owner)
        if new_cell != self._last_cell:
            old_cell = self._last_cell
            self._last_cell = new_cell
            if old_cell is not None and tile_map is not None and hasattr(tile_map, "_on_object_cell_changed"):
                tile_map._on_object_cell_changed(owner, old_cell, new_cell)
            if callable(self.on_cell_enter):
                self.on_cell_enter(owner, *new_cell)
