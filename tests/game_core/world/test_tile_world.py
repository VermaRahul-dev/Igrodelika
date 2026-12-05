from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from game_engine.hazards import (
    HAZARD_FIRE,
    HAZARD_NONE,
    HAZARD_POISON,
    HazardDamageEvent,
    HazardSystem,
)
from game_engine.worlds.tile.tile_map import TileMap
from game_engine.worlds.tile.tile_object import TileGameObject
from game_engine.worlds.tile.tile_world import TileWorld


# ===================================================================== #
#  1. TileMap: Bit-Packing, Elevation Cliffs, Domains & Serialization
# ===================================================================== #

def test_tilemap_bit_packing_and_rect_ops() -> None:
    tmap = TileMap(rows=10, cols=20, fog_enabled=True, hazards_enabled=False)

    # Set individual bit across byte boundary (col 7 and col 8)
    tmap.set_bit('collision', 2, 7, True)
    tmap.set_bit('collision', 2, 8, True)
    assert tmap.get_bit('collision', 2, 7) is True
    assert tmap.get_bit('collision', 2, 8) is True
    assert tmap.get_bit('collision', 2, 6) is False

    # Set multi-byte rectangle and unpack slice
    tmap.set_rect_bits('fog', 1, 3, 4, 15, True)
    unpacked = tmap.unpack_bit_rect('fog', 1, 3, 4, 15)
    assert unpacked.shape == (4, 13)
    assert np.all(unpacked)

    # Clear sub-rectangle inside the filled region
    tmap.set_rect_bits('fog', 2, 5, 3, 10, False)
    assert tmap.get_bit('fog', 2, 6) is False
    assert tmap.get_bit('fog', 1, 6) is True


def test_tilemap_elevation_cliffs_and_ramps() -> None:
    tmap = TileMap(rows=5, cols=5, hazards_enabled=False)
    height = tmap.add_data_layer('height', dtype=np.uint8, default=0)

    # Elevated plateau on cols 2..4
    height[:, 2:] = 1

    # Cliff between (2, 1) [h=0] and (2, 2) [h=1] blocks ground units
    assert tmap.can_traverse_step(2, 1, 2, 2, domain='ground') is False

    # Air units ignore elevation cliffs
    assert tmap.can_traverse_step(2, 1, 2, 2, domain='air') is True

    # Adding a ramp at (2, 2) allows ground traversal between levels
    tmap.set_bit('ramps', 2, 2, True)
    assert tmap.can_traverse_step(2, 1, 2, 2, domain='ground') is True

    # Steep cliff of height diff 2 remains blocked even with a ramp
    height[2, 3] = 3
    assert tmap.can_traverse_step(2, 2, 2, 3, domain='ground') is False


def test_tilemap_multi_domain_costs_and_npz_roundtrip(tmp_path: Path) -> None:
    tmap = TileMap(rows=8, cols=8, fog_enabled=True, hazards_enabled=True)
    tmap.add_visual_layer('ground', z_index=0, default=1)
    tmap.add_visual_layer('roof', z_index=10, default=0)

    tmap.add_movement_domain('naval', default_cost=math.inf)
    tmap.add_movement_domain('submarine', default_cost=math.inf)
    tmap.add_movement_domain('air', default_cost=1.0)

    # Deep water channel on rows 4..7
    tmap.set_move_cost_rect(4, 0, 7, 7, math.inf, domain='ground')
    tmap.set_move_cost_rect(4, 0, 7, 7, 1.0, domain='naval')
    tmap.set_move_cost_rect(4, 0, 7, 7, 1.0, domain='submarine')

    assert math.isinf(tmap.get_move_cost(5, 5, domain='ground'))
    assert tmap.get_move_cost(5, 5, domain='naval') == pytest.approx(1.0)
    assert tmap.get_move_cost(5, 5, domain='submarine') == pytest.approx(1.0)
    assert tmap.get_move_cost(5, 5, domain='air') == pytest.approx(1.0)

    # Verify visual slice ordering ignores data layers
    _, vis_slices = tmap.get_visible_visual_slices(0, 0, 7, 7)
    assert [name for name, _ in vis_slices] == ['ground', 'roof']

    # Save and reload via .npz
    archive = tmp_path / 'test_map.npz'
    tmap.save(archive)
    loaded = TileMap.load(archive)

    assert loaded.shape == (8, 8)
    assert loaded.fog_enabled is True
    assert loaded.hazards_enabled is True
    assert loaded.get_ordered_visual_layer_names() == ['ground', 'roof']
    assert loaded.get_move_cost(5, 5, domain='submarine') == pytest.approx(1.0)


# ===================================================================== #
#  2. EntityRegistry, Multi-Cell Buildings & Box Selection
# ===================================================================== #

def test_multi_cell_building_and_domain_blocking() -> None:
    tmap = TileMap(rows=10, cols=10, hazards_enabled=False)
    world = TileWorld(tmap)

    barracks = TileGameObject(
        entity_id='bld_1',
        kind='barracks',
        entity_type='building',
        row=2.0,
        col=3.0,
        footprint=(2, 3),  # Occupies rows 2..3, cols 3..5
        movement_domain='ground',
    )
    world.spawn(barracks)

    # All 6 footprint cells are blocked for ground, but open for air
    assert world.entities.is_cell_blocked(3, 5, domain='ground') is True
    assert world.entities.is_cell_blocked(3, 5, domain='air') is False

    # Viewport query spanning multiple footprint cells returns the building once
    visible = world.entities.query_rect(0, 0, 9, 9)
    assert [obj.entity_id for obj in visible] == ['bld_1']


def test_box_selection_filters_by_team_and_group_flag() -> None:
    tmap = TileMap(rows=10, cols=10, hazards_enabled=False)
    world = TileWorld(tmap, team_count=2)

    u1 = TileGameObject('u1', row=2.0, col=2.0, team_id=1, entity_type='unit')
    u2 = TileGameObject('u2', row=3.0, col=4.0, team_id=1, entity_type='unit')
    enemy = TileGameObject('e1', row=2.5, col=3.0, team_id=2, entity_type='unit')
    bld = TileGameObject('b1', row=3.0, col=3.0, team_id=1, entity_type='building')

    for obj in (u1, u2, enemy, bld):
        world.spawn(obj)

    selected = world.select_in_world_rect(1.0, 1.0, 5.0, 5.0, team_id=1)
    assert set(selected) == {'u1', 'u2'}
    assert world.selection.selected_ids == frozenset({'u1', 'u2'})


# ===================================================================== #
#  3. TileGameObject Movement, dt Timers & Lifetime Effects
# ===================================================================== #

def test_unit_movement_dt_timers_and_effect_lifetime() -> None:
    tmap = TileMap(rows=10, cols=10, hazards_enabled=False)
    world = TileWorld(tmap)

    arrived_flag = {'done': False}
    timer_fired = {'count': 0}

    unit = TileGameObject(
        entity_id='scout_1',
        row=0.0,
        col=0.0,
        speed=2.0,  # 2 tiles per second
        facing_mode='flip_x',
    )
    unit.move_along([(0.0, 4.0)], on_arrive=lambda _u: arrived_flag.update(done=True))
    unit.schedule_once(1.5, lambda _u, _w: timer_fired.update(count=timer_fired['count'] + 1))

    boom = TileGameObject(
        entity_id='vfx_boom',
        is_effect=True,
        row=5.0,
        col=5.0,
        lifetime=0.5,
    )

    world.spawn(unit)
    world.spawn(boom)

    # Advance 1.0 second: unit moves 2 tiles, boom expires (0.5s lifetime), timer not yet fired
    world.update(1.0)
    assert unit.col == pytest.approx(2.0)
    assert unit.flip_x is False
    assert world.entities.get('vfx_boom') is None
    assert timer_fired['count'] == 0
    assert arrived_flag['done'] is False

    # Advance another 1.0 second: timer fires at 1.5s, unit arrives at col 4.0 at 2.0s
    world.update(1.0)
    assert unit.col == pytest.approx(4.0)
    assert timer_fired['count'] == 1
    assert arrived_flag['done'] is True
    assert unit.is_moving is False


# ===================================================================== #
#  4. HazardSystem: Power Scaling, Immunities, Domain Rules & Decay
# ===================================================================== #

def test_hazard_system_scaling_immunities_and_decay() -> None:
    tmap = TileMap(rows=6, cols=6, hazards_enabled=True)
    hazards = HazardSystem(ttl_step_interval=1.0, fade_threshold=2)
    world = TileWorld(tmap, hazard_updater=hazards.update)

    # Apply max-power poison cloud (255) at (2, 2) for 3 seconds
    tmap.apply_hazard_rect(2, 2, 2, 2, hazard_type=HAZARD_POISON, ttl=3, power=255)
    # Apply fire at (4, 4)
    tmap.apply_hazard_rect(4, 4, 4, 4, hazard_type=HAZARD_FIRE, ttl=2, power=255)

    human = TileGameObject(
        entity_id='marine',
        row=2.0,
        col=2.0,
        props={'hp': 100.0},
    )
    robot = TileGameObject(
        entity_id='bot',
        row=2.0,
        col=2.0,
        immune_tags={'mechanical'},
        props={'hp': 100.0},
    )
    chopper = TileGameObject(
        entity_id='heli',
        row=4.0,
        col=4.0,
        movement_domain='air',
        props={'hp': 100.0},
    )

    world.spawn(human)
    world.spawn(robot)
    world.spawn(chopper)

    # Tick 1.0s: human takes 12 DPS poison damage; robot is immune; chopper flies over fire
    world.update(1.0)

    assert human.props['hp'] == pytest.approx(88.0)
    assert human.props['facemod_state'] == 'poisoned'
    assert robot.props['hp'] == pytest.approx(100.0)
    assert chopper.props['hp'] == pytest.approx(100.0)

    events = world.drain_events()
    dmg_events = [e for e in events if isinstance(e, HazardDamageEvent)]
    assert len(dmg_events) == 1
    first_event, = dmg_events
    assert first_event.entity_id == 'marine'
    
    # Tick 2 more seconds: poison TTL (3 -> 0) expires and clears map cell
    world.update(1.0)
    world.update(1.0)
    assert tmap.get_tile('hazard_type', 2, 2) == HAZARD_NONE
    assert tmap.get_tile('hazard_power', 2, 2) == 0

    # Next tick clears active_hazard from human
    world.update(0.1)
    assert 'active_hazard' not in human.props
