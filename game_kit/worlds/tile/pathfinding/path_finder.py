"""
Grid Pathfinding Core — Unified graph search abstractions for 2D tile maps.

Algorithm Comparison (`f = g + h`)
==================================
All supported algorithms traverse the same 4- or 8-connected grid graph and differ
only in how they prioritize frontier nodes (`f`), whether they respect terrain
movement costs (`move_costs`), and whether they use a goal heuristic (`h`):

+------------+-----------+--------------------+---------------+-------------------------------------------+

| Algorithm  | Priority  | Terrain Costs (g)  | Heuristic (h) | Best Use Case                             |
+============+===========+====================+===============+===========================================+

| BFS        | FIFO      | Ignored (step = 1) | None          | Uniform-cost grids (fastest unweighted)   |
+------------+-----------+--------------------+---------------+-------------------------------------------+

| Dijkstra   | f = g     | Respected          | None (h = 0)  | Tactical movement ranges / nearest target |
+------------+-----------+--------------------+---------------+-------------------------------------------+

| Greedy     | f = h     | Ignored            | Respected     | Fast approximate chase (not guaranteed    |
| Best-First |           |                    |               | shortest path)                            |
+------------+-----------+--------------------+---------------+-------------------------------------------+

| A*         | f = g + h | Respected          | Respected     | Optimal weighted path from A to B         |
+------------+-----------+--------------------+---------------+-------------------------------------------+

Movement & Fog Rules:
  - 4-directional (`diagonal=False`): orthogonal steps with base cost `1.0`.
  - 8-directional (`diagonal=True`): adds diagonal steps with base cost `sqrt(2)`.
  - Corner cutting (`allow_corner_cutting=False`): blocks diagonal steps when
    either adjacent orthogonal cell is impassable.
  - Fog awareness (`allow_unexplored=True`): treats unexplored cells (`fog == 0`)
    as passable without peeking at hidden obstacles inside them.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import math
from typing import Any, Protocol, runtime_checkable

SQRT2: float = math.sqrt(2)
DIRS_4: tuple[tuple[int, int, float], ...] = (
    (-1, 0, 1.0),
    (1, 0, 1.0),
    (0, -1, 1.0),
    (0, 1, 1.0),
)

DIRS_8: tuple[tuple[int, int, float], ...] = (
    (-1, 0, 1.0),
    (1, 0, 1.0),
    (0, -1, 1.0),
    (0, 1, 1.0),
    (-1, -1, SQRT2),
    (-1, 1, SQRT2),
    (1, -1, SQRT2),
    (1, 1, SQRT2),
)


@runtime_checkable
class PathfindingGridA(Protocol):
    """Minimal grid interface satisfied by `TileMap` or custom grid wrappers."""

    @property
    def rows(self) -> int: ...

    @property
    def cols(self) -> int: ...

    def get_move_cost(self, row: int, col: int) -> float:
        """Return traversal cost for `(row, col)`. `math.inf` (or `<= 0`) means impassable."""
        ...


@dataclass(slots=True)
class PathResult:
    """Outcome of a grid pathfinding query."""

    path: list[tuple[int, int]] = field(default_factory=list)
    cost: float = 0.0
    visited: list[tuple[int, int]] = field(default_factory=list)
    reached_goal: bool = False

    @property
    def found(self) -> bool:
        return bool(self.path)


class GridPathfinderA(ABC):
    """Abstract base class for 4- and 8-directional grid pathfinders."""

    def __init__(
        self,
        *,
        diagonal: bool = True,
        allow_corner_cutting: bool = False,
        allow_unexplored: bool = True,
        fallback_nearest: bool = False,
        track_visited: bool = False,
    ):
        self.diagonal = bool(diagonal)
        self.allow_corner_cutting = bool(allow_corner_cutting)
        self.allow_unexplored = bool(allow_unexplored)
        self.fallback_nearest = bool(fallback_nearest)
        self.track_visited = bool(track_visited)

    @property
    def directions(self) -> tuple[tuple[int, int, float], ...]:
        return DIRS_8 if self.diagonal else DIRS_4

    def _cell_cost(
        self,
        grid: PathfindingGridA,
        row: int,
        col: int,
        fog: Any = None,
    ) -> float:
        """Return effective traversal cost for `(row, col)`, or `math.inf` if blocked."""
        if not (0 <= row < grid.rows and 0 <= col < grid.cols):
            return math.inf

        if fog is not None:
            fog_val = int(fog[row, col]) if hasattr(fog, 'ndim') else int(fog[row][col])
            if fog_val == 0:
                return 1.0 if self.allow_unexplored else math.inf

        cost = float(grid.get_move_cost(row, col))
        if cost <= 0.0 or math.isnan(cost):
            return math.inf
        return cost

    def _can_step(
        self,
        grid: PathfindingGridA,
        r: int,
        c: int,
        dr: int,
        dc: int,
        fog: Any = None,
    ) -> float:
        """Return target cell base cost if step `(r, c) -> (r+dr, c+dc)` is legal, else `math.inf`."""
        nr, nc = r + dr, c + dc
        target_cost = self._cell_cost(grid, nr, nc, fog=fog)
        if math.isinf(target_cost):
            return math.inf

        if dr != 0 and dc != 0 and not self.allow_corner_cutting:
            if math.isinf(self._cell_cost(grid, r + dr, c, fog=fog)):
                return math.inf
            if math.isinf(self._cell_cost(grid, r, c + dc, fog=fog)):
                return math.inf

        return target_cost

    def _heuristic(self, r: int, c: int, gr: int, gc: int, min_cost: float = 1.0) -> float:
        """Admissible heuristic scaled by `min_cost` (Manhattan for 4-dir, Octile for 8-dir)."""
        dr = abs(gr - r)
        dc = abs(gc - c)
        if self.diagonal:
            d_min, d_max = (dr, dc) if dr < dc else (dc, dr)
            dist = (d_max - d_min) + SQRT2 * d_min
        else:
            dist = float(dr + dc)
        return dist * min_cost

    @staticmethod
    def _reconstruct_path(
        came_from: dict[tuple[int, int], tuple[int, int] | None],
        start: tuple[int, int],
        target: tuple[int, int],
    ) -> list[tuple[int, int]]:
        if target == start or target not in came_from:
            return []
        path: list[tuple[int, int]] = []
        cur: tuple[int, int] | None = target
        while cur is not None and cur != start:
            path.append(cur)
            cur = came_from[cur]
        path.reverse()
        return path

    @abstractmethod
    def find_path(
        self,
        grid: PathfindingGridA,
        start: tuple[int, int],
        goal: tuple[int, int],
        *,
        fog: Any = None,
        min_step_cost: float = 1.0,
    ) -> PathResult:
        """Compute a path from `start` to `goal` on `grid`."""
        raise NotImplementedError
