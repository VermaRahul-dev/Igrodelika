from __future__ import annotations

import pytest

from game_engine.worlds.tile.tile_map import TileMap
from game_engine.worlds.tile.tile_object import (
    DIRTY_ANIM,
    DIRTY_POS,
    DIRTY_TRANSFORM,
    DIRTY_VISUAL,
    TileGameObject,
    TilePhysicsGameObject,
)
from game_engine.worlds.tile.tile_world import TileWorld

TILE_NONE = 0
TILE_GRASS = 1
TILE_SWAMP = 2
TILE_ROAD = 3
TILE_WALL = 1


@pytest.fixture
def world_env() -> tuple[TileWorld, TileMap]:
    tmap = TileMap(rows=10, cols=10, fog_enabled=True, hazards_enabled=False)
    tmap.add_visual_layer(
        'terrain',
        default=TILE_GRASS,
        z_index=0,
        move_costs={
            TILE_GRASS: 1.0,
            TILE_SWAMP: 2.0,
            TILE_ROAD: 0.5,
        },
    )
    tmap.add_visual_layer(
        'walls',
        default=TILE_NONE,
        z_index=1,
        blocks_move=True,
        blocks_vision=True,
    )
    world = TileWorld(tmap, team_count=2)
    return world, tmap


def test_dirty_flags_coalescing_and_tracked_props() -> None:
    hero = TileGameObject(
        entity_id='hero',
        kind='knight',
        row=1.0,
        col=1.0,
        assets={
            'idle': 'knight_idle',
            'walk': 'knight_walk',
            'open': 'chest_open',
        },
        props={'hp': 100, 'mana': 50},
    )
    hero._dirty_mask = 0

    hero.row = 2.0
    hero.angle = 90.0
    hero.props['hp'] = 80

    assert hero._dirty_mask & DIRTY_POS
    assert hero._dirty_mask & DIRTY_TRANSFORM
    assert hero._dirty_mask & DIRTY_VISUAL
    assert not (hero._dirty_mask & DIRTY_ANIM)

    hero._dirty_mask = 0
    hero.state = 'idle'
    assert hero._dirty_mask == 0

    hero.state = 'walk'
    assert hero.current_asset == 'knight_walk'
    assert hero._dirty_mask & DIRTY_VISUAL

    hero._dirty_mask = 0
    hero.playing = False
    assert hero._dirty_mask & DIRTY_ANIM

    hero._dirty_mask = 0
    hero.state = 'open'
    assert hero.current_asset == 'chest_open'
    assert hero._dirty_mask & DIRTY_VISUAL


def test_smooth_movement_and_terrain_speed_cost(world_env: tuple[TileWorld, TileMap]) -> None:
    world, tmap = world_env
    tmap.set_tile('terrain', 0, 1, TILE_SWAMP)

    arrived: list[str] = list()
    unit = TileGameObject(entity_id='u1', row=0.0, col=0.0, speed=2.0, use_terrain_cost=True)
    world.spawn(unit)

    unit.move_along([(0, 1), (0, 2)], on_arrive=lambda u: arrived.append(u.entity_id))

    world.update(0.5)
    assert unit.col == pytest.approx(1.0, abs=1e-4)
    assert unit.is_moving is True

    world.update(0.5)
    assert unit.col == pytest.approx(1.5, abs=1e-4)
    assert arrived == list()

    world.update(0.5)
    assert unit.col == pytest.approx(2.0, abs=1e-4)
    assert unit.is_moving is False
    assert arrived == ['u1']


def test_unit_occupancy_and_dynamic_spell_layers(world_env: tuple[TileWorld, TileMap]) -> None:
    world, tmap = world_env
    blocker = TileGameObject(entity_id='golem', row=4.0, col=4.0, blocks_cell=True)
    world.spawn(blocker)

    assert world.entities.is_cell_blocked(4, 4) is True
    assert world.entities.is_cell_blocked(4, 4, ignore_entity_id='golem') is False

    blocker.teleport(4, 5)
    world.entities.sync_spatial_index()
    assert world.entities.is_cell_blocked(4, 4) is False
    assert world.entities.is_cell_blocked(4, 5) is True

    tmap.add_visual_layer('smoke_spell', default=0, z_index=5, blocks_vision=True)
    tmap.set_tile('smoke_spell', 1, 1, 1)
    assert tmap.blocks_sight(1, 1) is True


def test_physics_game_object_impulse_and_gravity(world_env: tuple[TileWorld, TileMap]) -> None:
    world, _ = world_env
    ball = TilePhysicsGameObject(entity_id='ball', row=5.0, col=2.0, mass=2.0, drag=0.0)
    ball.ay = 10.0
    ball.apply_impulse(6.0, -8.0)

    world.spawn(ball)
    world.update(0.5)

    assert ball.col == pytest.approx(3.5, abs=1e-4)
    assert ball.row == pytest.approx(5.5, abs=1e-4)


def test_facing_modes_and_directional_clip_mirroring() -> None:
    u_flip = TileGameObject(entity_id='f1', row=0.0, col=2.0, speed=10.0, facing_mode='flip_x')
    u_flip.move_along([(0, 0)])
    u_flip.step(0.05)
    assert u_flip.flip_x is True

    u_dir = TileGameObject(
        entity_id='d1',
        row=2.0,
        col=2.0,
        speed=10.0,
        facing_mode='directional_clips',
        assets={
            'walk_right': 'hero_walk_r',
            'idle_right': 'hero_idle_r',
            'walk_up': 'hero_walk_u',
        },
    )
    u_dir.move_along([(2, 0)])
    u_dir.step(0.05)
    assert u_dir.state == 'walk_right'
    assert u_dir.current_asset == 'hero_walk_r'
    assert u_dir.flip_x is True

    u_dir.step(0.5)
    assert u_dir.state == 'idle_right'
    assert u_dir.current_asset == 'hero_idle_r'
    assert u_dir.flip_x is True


def test_on_cell_enter_fires_once_per_cell(world_env: tuple[TileWorld, TileMap]) -> None:
    world, _ = world_env
    entered_cells: list[tuple[int, int]] = list()

    hero = TileGameObject(entity_id='hero', row=0.0, col=0.0, speed=2.0)
    hero.on_cell_enter = lambda _obj, r, c: entered_cells.append((r, c))
    world.spawn(hero)

    hero.move_along([(0, 1), (0, 2)])
    for _ in range(10):
        world.update(0.1)

    assert entered_cells == [(0, 1), (0, 2)]
