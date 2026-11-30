from __future__ import annotations

from collections import deque
import heapq
import math
from typing import Any

from .path_finder import GridPathfinderA, PathfindingGridA, PathResult


class ListGridAdapter:
    """Lightweight wrapper allowing plain 2D Python lists (`obstacles` / `costs`) to satisfy `PathfindingGridA`."""

    def __init__(self, grid: list[list[int | float]], weighted: bool = False):
        self._grid = grid
        self._rows = len(grid)
        if self._rows > 0:
            first_row, *_ = grid
            self._cols = len(first_row)
        else:
            self._cols = 0
        self._weighted = weighted

    @property
    def rows(self) -> int:
        return self._rows

    @property
    def cols(self) -> int:
        return self._cols

    def get_move_cost(self, row: int, col: int) -> float:
        val = self._grid[row][col]
        if self._weighted:
            return float(val)
        return math.inf if val else 1.0


def _dist_sq_to(cell: tuple[int, int], gr: int, gc: int) -> int:
    cr, cc = cell
    return (cr - gr) ** 2 + (cc - gc) ** 2


class BFSPathfinder(GridPathfinderA):
    """Unweighted Breadth-First Search (fastest when all passable tiles have equal cost)."""

    def find_path(
        self,
        grid: PathfindingGridA,
        start: tuple[int, int],
        goal: tuple[int, int],
        *,
        fog: Any = None,
        min_step_cost: float = 1.0,
    ) -> PathResult:
        gr, gc = goal
        if not (0 <= gr < grid.rows and 0 <= gc < grid.cols) or start == goal:
            return PathResult(reached_goal=(start == goal))

        if not self.fallback_nearest and math.isinf(self._cell_cost(grid, gr, gc, fog=fog)):
            return PathResult()

        queue = deque([start])
        came_from: dict[tuple[int, int], tuple[int, int] | None] = {start: None}
        visited_order: list[tuple[int, int]] = []

        while queue:
            cur = queue.popleft()
            if self.track_visited:
                visited_order.append(cur)
            if cur == goal:
                break

            r, c = cur
            for dr, dc, _ in self.directions:
                nxt = (r + dr, c + dc)
                if nxt in came_from:
                    continue
                if not math.isinf(self._can_step(grid, r, c, dr, dc, fog=fog)):
                    came_from[nxt] = cur
                    queue.append(nxt)

        reached = goal in came_from
        target = goal
        if not reached:
            if not self.fallback_nearest:
                return PathResult(visited=visited_order)
            target = min(came_from.keys(), key=lambda cell: _dist_sq_to(cell, gr, gc))

        path = self._reconstruct_path(came_from, start, target)
        return PathResult(
            path=path,
            cost=float(len(path)),
            visited=visited_order,
            reached_goal=reached,
        )


class _WeightedHeapPathfinder(GridPathfinderA):
    """Shared priority-queue search core for Dijkstra, A*, and Greedy Best-First."""

    def _priority(self, g: float, h: float) -> float:
        raise NotImplementedError

    def find_path(
        self,
        grid: PathfindingGridA,
        start: tuple[int, int],
        goal: tuple[int, int],
        *,
        fog: Any = None,
        min_step_cost: float = 1.0,
    ) -> PathResult:
        sr, sc = start
        gr, gc = goal
        if not (0 <= gr < grid.rows and 0 <= gc < grid.cols) or start == goal:
            return PathResult(reached_goal=(start == goal))

        if not self.fallback_nearest and math.isinf(self._cell_cost(grid, gr, gc, fog=fog)):
            return PathResult()

        h0 = self._heuristic(sr, sc, gr, gc, min_cost=min_step_cost)
        heap: list[tuple[float, float, tuple[int, int]]] = [(self._priority(0.0, h0), 0.0, start)]
        came_from: dict[tuple[int, int], tuple[int, int] | None] = {start: None}
        best_g: dict[tuple[int, int], float] = {start: 0.0}
        visited_order: list[tuple[int, int]] = []

        while heap:
            _, g, cur = heapq.heappop(heap)
            if g > best_g.get(cur, math.inf):
                continue

            if self.track_visited:
                visited_order.append(cur)
            if cur == goal:
                break

            r, c = cur
            for dr, dc, base_dist in self.directions:
                cell_cost = self._can_step(grid, r, c, dr, dc, fog=fog)
                if math.isinf(cell_cost):
                    continue

                nr, nc = r + dr, c + dc
                nxt = (nr, nc)
                new_g = g + base_dist * cell_cost
                if new_g < best_g.get(nxt, math.inf):
                    best_g[nxt] = new_g
                    came_from[nxt] = cur
                    h = self._heuristic(nr, nc, gr, gc, min_cost=min_step_cost)
                    heapq.heappush(heap, (self._priority(new_g, h), new_g, nxt))

        reached = goal in best_g
        target = goal
        if not reached:
            if not self.fallback_nearest:
                return PathResult(visited=visited_order)
            target = min(best_g.keys(), key=lambda cell: _dist_sq_to(cell, gr, gc))

        path = self._reconstruct_path(came_from, start, target)
        return PathResult(
            path=path,
            cost=best_g.get(target, 0.0),
            visited=visited_order,
            reached_goal=reached,
        )


class DijkstraPathfinder(_WeightedHeapPathfinder):
    """Uniform-cost / Dijkstra search (`f = g`). Also computes tactical movement ranges."""

    def _priority(self, g: float, h: float) -> float:
        return g

    def reachable_cells(
        self,
        grid: PathfindingGridA,
        start: tuple[int, int],
        max_cost: float,
        *,
        fog: Any = None,
    ) -> dict[tuple[int, int], float]:
        """Return `{cell: min_cost}` for all cells reachable within `max_cost` movement points."""
        sr, sc = start
        if not (0 <= sr < grid.rows and 0 <= sc < grid.cols):
            return {}

        heap: list[tuple[float, tuple[int, int]]] = [(0.0, start)]
        best_g: dict[tuple[int, int], float] = {start: 0.0}

        while heap:
            g, cur = heapq.heappop(heap)
            if g > best_g.get(cur, math.inf):
                continue
            r, c = cur
            for dr, dc, base_dist in self.directions:
                cell_cost = self._can_step(grid, r, c, dr, dc, fog=fog)
                if math.isinf(cell_cost):
                    continue
                new_g = g + base_dist * cell_cost
                nxt = (r + dr, c + dc)
                if new_g <= max_cost and new_g < best_g.get(nxt, math.inf):
                    best_g[nxt] = new_g
                    heapq.heappush(heap, (new_g, nxt))

        return best_g


class AStarPathfinder(_WeightedHeapPathfinder):
    """Optimal heuristic pathfinder (`f = g + h`)."""

    def _priority(self, g: float, h: float) -> float:
        return g + h


class GreedyPathfinder(_WeightedHeapPathfinder):
    """Greedy Best-First search (`f = h`) — fast goal-directed search without optimality guarantee."""

    def _priority(self, g: float, h: float) -> float:
        return h
