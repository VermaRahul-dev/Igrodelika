from __future__ import annotations

import math
import pytest

from game_engine.worlds.tile.pathfinding.algorithms import (
    AStarPathfinder,
    DijkstraPathfinder,
)
from game_engine.worlds.tile.tile_map import TileMap

# Tile ID constants for numeric NumPy layers
TILE_NONE = 0
TILE_GRASS = 1
TILE_ROAD = 2
TILE_SWAMP = 3
TILE_WATER = 1
TILE_TREE = 1
TILE_WALL = 1


def test_layers_move_costs_and_vision_blocking() -> None:
    tmap = TileMap(rows=5, cols=5, hazards_enabled=False)
    tmap.add_visual_layer(
        'terrain',
        z_index=0,
        default=TILE_GRASS,
        move_costs={
            TILE_GRASS: 1.0,
            TILE_ROAD: 0.5,
            TILE_SWAMP: 3.0,
        },
    )
    # Water: blocks ground movement, does not block line of sight
    tmap.add_visual_layer(
        'water',
        z_index=1,
        default=TILE_NONE,
        blocks_move=True,
        blocks_vision=False,
    )
    # Trees: block both ground movement and line of sight
    tmap.add_visual_layer(
        'trees',
        z_index=2,
        default=TILE_NONE,
        blocks_move=True,
        blocks_vision=True,
    )

    assert tmap.get_move_cost(0, 0) == pytest.approx(1.0)
    assert tmap.is_passable(0, 0) is True
    assert tmap.blocks_sight(0, 0) is False

    # Change terrain to fast road (0.5); repeated set returns False
    assert tmap.set_tile('terrain', 0, 1, TILE_ROAD) is True
    assert tmap.set_tile('terrain', 0, 1, TILE_ROAD) is False
    assert tmap.get_move_cost(0, 1) == pytest.approx(0.5)

    # Slowing swamp (3.0)
    tmap.set_tile('terrain', 0, 2, TILE_SWAMP)
    assert tmap.get_move_cost(0, 2) == pytest.approx(3.0)

    # Place water: blocks movement, keeps vision open
    tmap.set_tile('water', 1, 1, TILE_WATER)
    assert tmap.is_passable(1, 1) is False
    assert math.isinf(tmap.get_move_cost(1, 1))
    assert tmap.blocks_sight(1, 1) is False

    # Place tree: blocks both movement and vision
    tmap.set_tile('trees', 2, 2, TILE_TREE)
    assert tmap.is_passable(2, 2) is False
    assert tmap.blocks_sight(2, 2) is True

    # Chop down tree -> passability and sight automatically restored
    tmap.set_tile('trees', 2, 2, TILE_NONE)
    assert tmap.is_passable(2, 2) is True
    assert tmap.blocks_sight(2, 2) is False


def test_bulk_set_cells_and_clear_layer_diff() -> None:
    tmap = TileMap(rows=4, cols=4, hazards_enabled=False)
    tmap.add_visual_layer('highlights', z_index=5, default=0)

    changed = tmap.set_cells('highlights', [(0, 0), (0, 1), (1, 1), (99, 99)], value=1)
    assert changed == {(0, 0), (0, 1), (1, 1)}

    # Setting identical values again yields an empty diff
    assert tmap.set_cells('highlights', [(0, 0), (0, 1)], value=1) == set()

    cleared = tmap.clear_layer('highlights')
    assert cleared == {(0, 0), (0, 1), (1, 1)}
    assert tmap.get_tile('highlights', 0, 0) == 0


def test_fog_of_war_los_and_diff_updates() -> None:
    tmap = TileMap(rows=7, cols=7, fog_enabled=True, hazards_enabled=False)
    tmap.add_visual_layer('walls', z_index=1, default=TILE_NONE, blocks_move=True, blocks_vision=True)

    # Wall at (2, 4) blocks line of sight to (2, 5)
    tmap.set_tile('walls', 2, 4, TILE_WALL)

    changed1, new_walls1 = tmap.update_fog([(2, 2, 3)])
    # Wall itself at (2, 4) is visible and reported as newly discovered
    assert (2, 4) in new_walls1
    assert tmap.get_fog(2, 4) == TileMap.FOG_VISIBLE
    # Cell behind the wall remains unexplored
    assert tmap.get_fog(2, 5) == TileMap.FOG_UNEXPLORED
    assert (2, 5) not in changed1

    # Move observer to (2, 0): distance to (2, 4) is 4 > 3 -> transitions VISIBLE (2) -> EXPLORED (1)
    changed2, new_walls2 = tmap.update_fog([(2, 0, 3)])
    assert new_walls2 == set()
    assert (2, 4) in changed2
    assert tmap.get_fog(2, 4) == TileMap.FOG_EXPLORED
    assert tmap.get_fog(2, 0) == TileMap.FOG_VISIBLE


def test_multi_source_fog_of_war() -> None:
    tmap = TileMap(rows=10, cols=10, fog_enabled=True, hazards_enabled=False)
    tmap.add_visual_layer('walls', z_index=1, default=TILE_NONE, blocks_move=True, blocks_vision=True)

    changed, _ = tmap.update_fog([(1, 1, 2), (8, 8, 2)])
    assert (1, 1) in changed and tmap.get_fog(1, 1) == TileMap.FOG_VISIBLE
    assert (8, 8) in changed and tmap.get_fog(8, 8) == TileMap.FOG_VISIBLE
    assert tmap.get_fog(5, 5) == TileMap.FOG_UNEXPLORED


def test_tile_map_integration_with_astar_and_dijkstra() -> None:
    tmap = TileMap(rows=4, cols=5, hazards_enabled=False)
    tmap.add_visual_layer(
        'terrain',
        z_index=0,
        default=TILE_GRASS,
        move_costs={
            TILE_GRASS: 1.0,
            TILE_ROAD: 0.5,
            TILE_SWAMP: 6.0,
        },
    )
    tmap.add_visual_layer('walls', z_index=1, default=TILE_NONE, blocks_move=True, blocks_vision=True)

    # Row 1 (1..3) is expensive swamp (6.0); row 0 (0..4) is fast road (0.5)
    tmap.set_cells('terrain', [(1, 1), (1, 2), (1, 3)], value=TILE_SWAMP)
    tmap.set_cells('terrain', [(0, 0), (0, 1), (0, 2), (0, 3), (0, 4)], value=TILE_ROAD)

    astar = AStarPathfinder(diagonal=False)
    res = astar.find_path(tmap, (1, 0), (1, 4), min_step_cost=0.5)

    assert res.reached_goal is True
    assert (1, 2) not in res.path
    assert (0, 2) in res.path

    dijkstra = DijkstraPathfinder(diagonal=False)
    reachable = dijkstra.reachable_cells(tmap, start=(0, 0), max_cost=1.5)
    # Moving along road (cost 0.5 per step) with budget 1.5 reaches 3 cells right
    assert (0, 3) in reachable and reachable[(0, 3)] == pytest.approx(1.5)
