from __future__ import annotations

import math
import pytest

from game_core.pathfinding import AStarPathfinder, DijkstraPathfinder
from game_core.world import TileMap


@pytest.mark.parametrize('use_numpy', [True, False])
def test_layers_move_costs_and_vision_blocking(use_numpy: bool):
    tmap = TileMap(rows=5, cols=5, use_numpy=use_numpy)
    tmap.add_layer(
        'terrain',
        default='grass',
        move_costs={'grass': 1.0, 'road': 0.5, 'swamp': 3.0},
    )
    # Вода/низкий забор: пройти нельзя, но обзор не закрывает
    tmap.add_layer('water', default=False, blocks_move=True, blocks_vision=False)
    # Деревья: закрывают и проход, и обзор
    tmap.add_layer('trees', default=None, blocks_move=True, blocks_vision=True)

    assert tmap.get_move_cost(0, 0) == pytest.approx(1.0)
    assert tmap.is_passable(0, 0) is True
    assert tmap.blocks_sight(0, 0) is False

    # Меняем рельеф (ускоряющая дорога 0.5)
    assert tmap.set_cell('terrain', 0, 1, 'road') is True
    assert tmap.set_cell('terrain', 0, 1, 'road') is False
    assert tmap.get_move_cost(0, 1) == pytest.approx(0.5)

    # Замедляющее болото (3.0)
    tmap.set_cell('terrain', 0, 2, 'swamp')
    assert tmap.get_move_cost(0, 2) == pytest.approx(3.0)

    # Ставим воду: блокирует проход, но не обзор
    tmap.set_cell('water', 1, 1, True)
    assert tmap.is_passable(1, 1) is False
    assert math.isinf(tmap.get_move_cost(1, 1))
    assert tmap.blocks_sight(1, 1) is False

    # Ставим дерево: блокирует и проход, и обзор
    tmap.set_cell('trees', 2, 2, 'pine')
    assert tmap.is_passable(2, 2) is False
    assert tmap.blocks_sight(2, 2) is True

    # Срубаем дерево — кэши проходимости и обзора автоматически восстанавливаются
    tmap.set_cell('trees', 2, 2, None)
    assert tmap.is_passable(2, 2) is True
    assert tmap.blocks_sight(2, 2) is False


@pytest.mark.parametrize('use_numpy', [True, False])
def test_bulk_set_cells_and_clear_layer_diff(use_numpy: bool):
    tmap = TileMap(rows=4, cols=4, use_numpy=use_numpy)
    tmap.add_layer('highlights', default=0)

    changed = tmap.set_cells('highlights', [(0, 0), (0, 1), (1, 1), (99, 99)], value=1)
    assert changed == {(0, 0), (0, 1), (1, 1)}

    # Повторный вызов с теми же данными возвращает пустой diff
    assert tmap.set_cells('highlights', [(0, 0), (0, 1)], value=1) == set()

    cleared = tmap.clear_layer('highlights')
    assert cleared == {(0, 0), (0, 1), (1, 1)}
    assert tmap.get_cell('highlights', 0, 0) == 0


@pytest.mark.parametrize('use_numpy', [True, False])
def test_fog_of_war_los_and_diff_updates(use_numpy: bool):
    tmap = TileMap(rows=7, cols=7, use_numpy=use_numpy)
    tmap.add_layer('walls', default=0, blocks_move=True, blocks_vision=True)

    # Стена в (2, 4) перекрывает обзор для (2, 5)
    tmap.set_cell('walls', 2, 4, 1)

    changed1, new_walls1 = tmap.update_fog([(2, 2, 3)])
    # Сама стена (2, 4) видна и возвращена как вновь открытая стена
    assert (2, 4) in new_walls1
    assert tmap.get_fog(2, 4) == TileMap.FOG_VISIBLE
    # Клетка (2, 5) за стеной осталась в тумане
    assert tmap.get_fog(2, 5) == TileMap.FOG_UNEXPLORED
    assert (2, 5) not in changed1

    # Сдвигаем героя в (2, 0): расстояние до (2, 4) равно 4 > 3 -> (2, 4) переходит из VISIBLE (2) в EXPLORED (1)
    changed2, new_walls2 = tmap.update_fog([(2, 0, 3)])
    assert new_walls2 == set()
    assert (2, 4) in changed2
    assert tmap.get_fog(2, 4) == TileMap.FOG_EXPLORED
    assert tmap.get_fog(2, 0) == TileMap.FOG_VISIBLE


@pytest.mark.parametrize('use_numpy', [True, False])
def test_multi_source_fog_of_war(use_numpy: bool):
    tmap = TileMap(rows=10, cols=10, use_numpy=use_numpy)
    tmap.add_layer('walls', default=0, blocks_move=True, blocks_vision=True)

    changed, _ = tmap.update_fog([(1, 1, 2), (8, 8, 2)])
    assert (1, 1) in changed and tmap.get_fog(1, 1) == TileMap.FOG_VISIBLE
    assert (8, 8) in changed and tmap.get_fog(8, 8) == TileMap.FOG_VISIBLE
    assert tmap.get_fog(5, 5) == TileMap.FOG_UNEXPLORED


@pytest.mark.parametrize('use_numpy', [True, False])
def test_tile_map_integration_with_astar_and_dijkstra(use_numpy: bool):
    tmap = TileMap(rows=4, cols=5, use_numpy=use_numpy)
    tmap.add_layer(
        'terrain',
        default='grass',
        move_costs={'grass': 1.0, 'road': 0.5, 'swamp': 6.0},
    )
    tmap.add_layer('walls', default=0, blocks_move=True, blocks_vision=True)

    # Прямой ряд (1, 1..3) — дорогое болото (6.0), сверху (0, 0..4) — быстрая дорога (0.5)
    tmap.set_cells('terrain', [(1, 1), (1, 2), (1, 3)], value='swamp')
    tmap.set_cells('terrain', [(0, 0), (0, 1), (0, 2), (0, 3), (0, 4)], value='road')

    astar = AStarPathfinder(diagonal=False)
    res = astar.find_path(tmap, (1, 0), (1, 4), min_step_cost=0.5)

    assert res.reached_goal is True
    assert (1, 2) not in res.path
    assert (0, 2) in res.path

    dijkstra = DijkstraPathfinder(diagonal=False)
    reachable = dijkstra.reachable_cells(tmap, start=(0, 0), max_cost=1.5)
    # По дороге (цена 0.5 за шаг) за 1.5 ОД можно пройти 3 клетки вправо
    assert (0, 3) in reachable and reachable[(0, 3)] == pytest.approx(1.5)
