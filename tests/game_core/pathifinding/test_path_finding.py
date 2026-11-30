from __future__ import annotations

import math
import pytest

from game_core.pathfinding import (

    AStarPathfinder,
    BFSPathfinder,
    DijkstraPathfinder,
    GreedyPathfinder,
    ListGridAdapter,
)


def _bin_grid(rows: tuple[str, ...]) -> list[list[int]]:
    return [[int(ch) for ch in r] for r in rows]


# ---------------------------------------------------------------------- #
#  1. Basic 4-dir vs 8-dir & Corner Cutting
# ---------------------------------------------------------------------- #

@pytest.mark.parametrize(
    'finder_cls',
    [BFSPathfinder, DijkstraPathfinder, AStarPathfinder, GreedyPathfinder],
)
def test_open_grid_4dir_vs_8dir(finder_cls):
    grid = ListGridAdapter(_bin_grid(('00000', '00000', '00000', '00000', '00000')))

    f4 = finder_cls(diagonal=False)
    res4 = f4.find_path(grid, (0, 0), (3, 3))
    assert res4.reached_goal is True
    assert len(res4.path) == 6
    assert res4.path[-1] == (3, 3)

    f8 = finder_cls(diagonal=True)
    res8 = f8.find_path(grid, (0, 0), (3, 3))
    assert res8.reached_goal is True
    assert res8.path == [(1, 1), (2, 2), (3, 3)]


def test_diagonal_corner_cutting_blocked_by_default():
    # Стена в (0, 1) мешает срезать угол при шаге (0, 0) -> (1, 1)
    obstacles = _bin_grid((
        '010',
        '000',
        '000',
    ))
    grid = ListGridAdapter(obstacles)

    strict = AStarPathfinder(diagonal=True, allow_corner_cutting=False)
    res_strict = strict.find_path(grid, (0, 0), (1, 1))
    assert res_strict.reached_goal is True
    assert res_strict.path == [(1, 0), (1, 1)]

    loose = AStarPathfinder(diagonal=True, allow_corner_cutting=True)
    res_loose = loose.find_path(grid, (0, 0), (1, 1))
    assert res_loose.path == [(1, 1)]


# ---------------------------------------------------------------------- #
#  2. Weighted Terrain (Dijkstra & A* vs BFS)
# ---------------------------------------------------------------------- #

def test_weighted_terrain_detour_in_astar_and_dijkstra():
    # Центр стоит 10.0 (болото), обход сверху и снизу — по 1.0
    costs = [
        [1.0, 1.0, 1.0, 1.0, 1.0],
        [1.0, 10.0, 10.0, 10.0, 1.0],
        [1.0, 1.0, 1.0, 1.0, 1.0],
    ]
    grid = ListGridAdapter(costs, weighted=True)

    # BFS игнорирует веса и идет прямо через болото (4 шага)
    bfs_res = BFSPathfinder(diagonal=False).find_path(grid, (1, 0), (1, 4))
    assert len(bfs_res.path) == 4
    assert (1, 2) in bfs_res.path

    # Dijkstra и A* обходят болото сверху или снизу (6 шагов, суммарная цена 6.0 < 31.0)
    for cls in (DijkstraPathfinder, AStarPathfinder):
        res = cls(diagonal=False).find_path(grid, (1, 0), (1, 4))
        assert res.reached_goal is True
        assert res.cost == pytest.approx(6.0)
        assert (1, 2) not in res.path


def test_astar_visits_fewer_nodes_than_dijkstra_on_open_map():
    grid = ListGridAdapter(_bin_grid(tuple('0' * 15 for _ in range(15))))
    start, goal = (2, 2), (12, 12)

    dijkstra = DijkstraPathfinder(diagonal=True, track_visited=True)
    astar = AStarPathfinder(diagonal=True, track_visited=True)

    res_d = dijkstra.find_path(grid, start, goal)
    res_a = astar.find_path(grid, start, goal)

    assert res_d.cost == pytest.approx(res_a.cost)
    assert len(res_a.visited) < len(res_d.visited)


# ---------------------------------------------------------------------- #
#  3. Fog of War & Fallback to Nearest Reachable Cell
# ---------------------------------------------------------------------- #

def test_fog_of_war_scouting_vs_strict():
    # В (0, 2) стоит стена, но она скрыта туманом (fog == 0)
    obstacles = _bin_grid((
        '0010',
        '0000',
    ))
    fog = _bin_grid((
        '2200',
        '2200',
    ))
    grid = ListGridAdapter(obstacles)

    # В режиме разведки (allow_unexplored=True) юнит не подглядывает в туман и строит прямой путь
    scout = AStarPathfinder(diagonal=False, allow_unexplored=True)
    res_scout = scout.find_path(grid, (0, 0), (0, 3), fog=fog)
    assert res_scout.reached_goal is True
    assert res_scout.path == [(0, 1), (0, 2), (0, 3)]

    # В строгом режиме (allow_unexplored=False) туман непроходим
    strict = AStarPathfinder(diagonal=False, allow_unexplored=False)
    res_strict = strict.find_path(grid, (0, 0), (0, 3), fog=fog)
    assert res_strict.found is False


def test_fallback_nearest_when_goal_is_walled_off():
    # Цель (0, 4) полностью окружена стенами
    obstacles = _bin_grid((
        '00010',
        '00011',
        '00000',
    ))
    grid = ListGridAdapter(obstacles)

    finder = AStarPathfinder(diagonal=False, fallback_nearest=True)
    res = finder.find_path(grid, (0, 0), (0, 4))

    assert res.reached_goal is False
    assert res.found is True
    assert res.path[-1] in {(0, 2), (2, 4)}


# ---------------------------------------------------------------------- #
#  4. Tactical Movement Range (DijkstraPathfinder.reachable_cells)
# ---------------------------------------------------------------------- #

def test_dijkstra_reachable_cells_movement_range():
    costs = [
        [1.0, 1.0, 2.0, 1.0],
        [1.0, math.inf, 1.0, 1.0],
        [1.0, 1.0, 1.0, 1.0],
    ]
    grid = ListGridAdapter(costs, weighted=True)
    dijkstra = DijkstraPathfinder(diagonal=False)

    reachable = dijkstra.reachable_cells(grid, start=(0, 0), max_cost=2.0)

    assert (0, 0) in reachable and reachable[(0, 0)] == 0.0
    assert (0, 1) in reachable and reachable[(0, 1)] == 1.0
    assert (1, 0) in reachable and reachable[(1, 0)] == 1.0
    assert (2, 0) in reachable and reachable[(2, 0)] == 2.0
    assert (1, 1) not in reachable
    assert (0, 2) not in reachable
