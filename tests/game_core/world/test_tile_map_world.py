"""
Headless in-memory tests for `TileMap`, `GameObject`, and `PhysicsGameObject`.
Verifies movement, terrain costs, dirty flags, reactive props, occupancy,
dynamic layers, and multi-team Fog of War without requiring Kivy UI.
"""
from __future__ import annotations

import unittest

from game_core.world.game_object import (
    DIRTY_ANIM,
    DIRTY_POS,
    DIRTY_TRANSFORM,
    DIRTY_VISUAL,
    GameObject,
    PhysicsGameObject,
)
from game_core.world.tile_map import TileMap


class TestWorldSimulation(unittest.TestCase):
    def setUp(self) -> None:
        self.tmap = TileMap(rows=10, cols=10, use_numpy=False)
        self.tmap.add_layer(
            'terrain',
            default='grass',
            z_index=0,
            move_costs={'grass': 1.0, 'swamp': 2.0, 'road': 0.5},
        )
        self.tmap.add_layer(
            'walls',
            default=0,
            z_index=1,
            blocks_move=True,
            blocks_vision=True,
        )

    def test_dirty_flags_coalescing_and_tracked_props(self) -> None:
        hero = GameObject(
            entity_id='hero',
            kind='knight',
            row=1.0,
            col=1.0,
            media={
                'idle': 'knight_idle',
                'walk': 'knight_walk',
                'open': 'chest_open',
            },
            props={'hp': 100, 'mana': 50},
        )
        hero._dirty_mask = 0

        # Изменяем сразу несколько групп свойств за один тик
        hero.row = 2.0
        hero.angle = 90.0
        hero.props['hp'] = 80

        self.assertTrue(hero._dirty_mask & DIRTY_POS)
        self.assertTrue(hero._dirty_mask & DIRTY_TRANSFORM)
        self.assertTrue(hero._dirty_mask & DIRTY_VISUAL)
        self.assertFalse(hero._dirty_mask & DIRTY_ANIM)

        # Повторное присвоение текущего состояния ('idle') не должно поднимать флаги
        hero._dirty_mask = 0
        hero.state = 'idle'
        self.assertEqual(hero._dirty_mask, 0)

        # Переключение на новое состояние ('walk') обновляет current_asset и поднимает DIRTY_VISUAL
        hero.state = 'walk'
        self.assertEqual(hero.current_asset, 'knight_walk')
        self.assertTrue(hero._dirty_mask & DIRTY_VISUAL)

        # Остановка воспроизведения поднимает DIRTY_ANIM
        hero._dirty_mask = 0
        hero.playing = False
        self.assertTrue(hero._dirty_mask & DIRTY_ANIM)

        # Переключение на статичный ассет ('open')
        hero._dirty_mask = 0
        hero.state = 'open'
        self.assertEqual(hero.current_asset, 'chest_open')
        self.assertTrue(hero._dirty_mask & DIRTY_VISUAL)

    def test_smooth_movement_and_terrain_speed_cost(self) -> None:
        self.tmap.set_cell('terrain', 0, 1, 'swamp')

        arrived = []
        unit = GameObject(entity_id='u1', row=0.0, col=0.0, speed=2.0, use_terrain_cost=True)
        self.tmap.add_object(unit)

        unit.move_along([(0, 1), (0, 2)], on_arrive=lambda u: arrived.append(u.entity_id))

        self.tmap.tick(0.5)
        self.assertAlmostEqual(unit.col, 1.0, places=4)
        self.assertTrue(unit.is_moving)

        self.tmap.tick(0.5)
        self.assertAlmostEqual(unit.col, 1.5, places=4)
        self.assertEqual(arrived, [])

        self.tmap.tick(0.5)
        self.assertAlmostEqual(unit.col, 2.0, places=4)
        self.assertFalse(unit.is_moving)
        self.assertEqual(arrived, ['u1'])

    def test_multi_team_fog_of_war_and_line_of_sight(self) -> None:
        self.tmap.set_cell('walls', 2, 3, 1)

        player_scout = GameObject(
            entity_id='scout',
            team='player',
            row=2.0,
            col=1.0,
            vision_radius=4,
        )
        orc_warrior = GameObject(
            entity_id='orc',
            team='enemy',
            row=7.0,
            col=7.0,
            vision_radius=3,
        )

        self.tmap.add_object(player_scout)
        self.tmap.add_object(orc_warrior)

        diffs = self.tmap.tick(0.016)
        self.assertIn('player', diffs)
        self.assertIn('enemy', diffs)

        self.assertEqual(self.tmap.get_fog(2, 1, team='player'), TileMap.FOG_VISIBLE)
        self.assertEqual(self.tmap.get_fog(2, 3, team='player'), TileMap.FOG_VISIBLE)
        self.assertEqual(self.tmap.get_fog(2, 4, team='player'), TileMap.FOG_UNEXPLORED)

        self.assertEqual(self.tmap.get_fog(7, 7, team='player'), TileMap.FOG_UNEXPLORED)
        self.assertEqual(self.tmap.get_fog(7, 7, team='enemy'), TileMap.FOG_VISIBLE)
        self.assertEqual(self.tmap.get_fog(2, 1, team='enemy'), TileMap.FOG_UNEXPLORED)

        player_scout.teleport(8, 1, tile_map=self.tmap)
        self.tmap.tick(0.016)
        self.assertEqual(self.tmap.get_fog(2, 1, team='player'), TileMap.FOG_EXPLORED)
        self.assertEqual(self.tmap.get_fog(8, 1, team='player'), TileMap.FOG_VISIBLE)
    def test_unit_occupancy_and_dynamic_spell_layers(self) -> None:
        blocker = GameObject(entity_id='golem', row=4.0, col=4.0, blocks_cell=True)
        self.tmap.add_object(blocker)

        self.assertFalse(self.tmap.is_passable(4, 4))
        self.assertTrue(self.tmap.is_passable(4, 4, ignore_entity_id='golem'))

        blocker.teleport(4, 5, tile_map=self.tmap)
        self.assertTrue(self.tmap.is_passable(4, 4))
        self.assertFalse(self.tmap.is_passable(4, 5))

        self.tmap.add_layer('smoke_spell', default=0, z_index=5, blocks_vision=True)
        self.tmap.set_cell('smoke_spell', 1, 1, 1)
        self.assertTrue(self.tmap.blocks_sight(1, 1))

        self.tmap.remove_layer('smoke_spell')
        self.assertFalse(self.tmap.blocks_sight(1, 1))

    def test_physics_game_object_impulse_and_gravity(self) -> None:
        ball = PhysicsGameObject(entity_id='ball', row=5.0, col=2.0, mass=2.0, drag=0.0)
        ball.ay = 10.0
        ball.apply_impulse(6.0, -8.0)

        self.tmap.add_object(ball)
        self.tmap.tick(0.5)

        self.assertAlmostEqual(ball.col, 3.5, places=4)
        self.assertAlmostEqual(ball.row, 5.5, places=4)

    def test_overlapping_allied_vision_and_unit_death(self) -> None:
        scout_a = GameObject(entity_id='a', team='player', row=3.0, col=2.0, vision_radius=3, blocks_cell=True)
        scout_b = GameObject(entity_id='b', team='player', row=3.0, col=4.0, vision_radius=3, blocks_cell=True)
        self.tmap.add_object(scout_a)
        self.tmap.add_object(scout_b)
        self.tmap.tick(0.016)

        self.assertEqual(self.tmap.get_fog(3, 3, team='player'), TileMap.FOG_VISIBLE)

        scout_a.teleport(9, 9, tile_map=self.tmap)
        self.tmap.tick(0.016)
        self.assertEqual(self.tmap.get_fog(3, 3, team='player'), TileMap.FOG_VISIBLE)

        self.tmap.remove_object('b')
        self.tmap.tick(0.016)
        self.assertTrue(self.tmap.is_passable(3, 4))
        self.assertEqual(self.tmap.get_fog(3, 3, team='player'), TileMap.FOG_EXPLORED)

    def test_facing_modes_and_directional_clip_mirroring(self) -> None:
        u_flip = GameObject(entity_id='f1', row=0.0, col=2.0, speed=10.0, facing_mode='flip_x')
        u_flip.move_along([(0, 0)])
        u_flip.step(0.05)
        self.assertTrue(u_flip.flip_x)

        u_dir = GameObject(
            entity_id='d1',
            row=2.0,
            col=2.0,
            speed=10.0,
            facing_mode='directional_clips',
            media={
                'walk_right': 'hero_walk_r',
                'idle_right': 'hero_idle_r',
                'walk_up': 'hero_walk_u',
            },
        )
        # Идем влево: walk_left нет -> берется walk_right с flip_x=True, но asset остается 'hero_walk_r'
        u_dir.move_along([(2, 0)])
        u_dir.step(0.05)
        self.assertEqual(u_dir.state, 'walk_right')
        self.assertEqual(u_dir.current_asset, 'hero_walk_r')
        self.assertTrue(u_dir.flip_x)

        # Доходим до конца -> idle_right с сохранением flip_x=True
        u_dir.step(0.5)
        self.assertEqual(u_dir.state, 'idle_right')
        self.assertEqual(u_dir.current_asset, 'hero_idle_r')
        self.assertTrue(u_dir.flip_x)

    def test_on_cell_enter_fires_once_per_cell_and_traps(self) -> None:
        entered_cells: list[tuple[int, int]] = []
        hero = GameObject(entity_id='h1', row=0.0, col=0.0, speed=2.0)
        hero.on_cell_enter = lambda obj, r, c: entered_cells.append((r, c))
        self.tmap.add_object(hero)

        hero.move_along([(0, 1), (0, 2)])
        for _ in range(11):
            self.tmap.tick(0.1)

        self.assertEqual(entered_cells, [(0, 1), (0, 2)])

    def test_layer_z_index_sorting_and_visibility(self) -> None:
        self.tmap.add_layer('roofs', z_index=10, visible=True)
        self.tmap.add_layer('ground_detail', z_index=-1, visible=True)

        self.assertEqual(
            self.tmap.visible_layer_names,
            ('ground_detail', 'terrain', 'walls', 'roofs'),
        )

        self.tmap.set_layer_visible('roofs', False)
        self.assertNotIn('roofs', self.tmap.visible_layer_names)


if __name__ == '__main__':
    unittest.main()
