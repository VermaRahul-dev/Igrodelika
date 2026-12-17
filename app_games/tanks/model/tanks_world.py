from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Any

from game_kit.world.protocols import WorldEvent
from game_kit.world import WorldCommand
from game_kit.worlds.tile.map.tile_collision import TileCollisionSystem
from game_kit.worlds.tile.tile_object import TileGameObject
from game_kit.worlds.tile.tile_world import TileWorld

TILE_GROUND = 0
TILE_BRICK = 1
TILE_STEEL = 2
TILE_WATER = 3
TILE_BASE = 4
TILE_BASE_DEAD = 5

CANOPY_NONE = 0
CANOPY_FOREST = 1

DIR_VECTORS: dict[str, tuple[int, int]] = {
    'up': (-1, 0),
    'down': (1, 0),
    'left': (0, -1),
    'right': (0, 1),
}

DIR_ANGLES: dict[str, float] = {
    'right': 0.0,
    'up': 90.0,
    'left': 180.0,
    'down': 270.0,
}


@dataclass(frozen=True, slots=True)
class SetPlayerMoveCommand(WorldCommand):
    direction: str | None = None


@dataclass(frozen=True, slots=True)
class PlayerFireCommand(WorldCommand):
    pass


@dataclass(frozen=True, slots=True)
class RestartTanksCommand(WorldCommand):
    pass


@dataclass(frozen=True, slots=True)
class TanksStateChangedEvent(WorldEvent):
    score: int = 0
    lives: int = 3
    enemies_remaining: int = 10
    step_event: str = ''


@dataclass(frozen=True, slots=True)
class TanksGameOverEvent(WorldEvent):
    won: bool = False
    score: int = 0


class TanksWorld(TileWorld):
    """Headless Battle City simulation world driven by ``.world`` level manifests."""

    def __init__(self) -> None:
        super().__init__(team_count=2, selection_enabled=False)

        self.player_tank: TileGameObject | None = None
        self.enemy_tanks: list[TileGameObject] = []
        self.bullets: list[TileGameObject] = []

        self._held_dir: str | None = None
        self._spawn_timer: float = 0.5
        self._enemies_to_spawn: int = 10

        self.score: int = 0
        self.lives: int = 3
        self.base_alive: bool = True
        self.game_over: bool = False
        self.won: bool = False

    @property
    def total_enemies(self) -> int:
        return int(self.metadata.get('total_enemies', 10))

    @property
    def max_active_enemies(self) -> int:
        return int(self.metadata.get('max_active_enemies', 4))

    @property
    def player_spawn(self) -> tuple[int, int]:
        raw = self.metadata.get('player_spawn', (14, 4))
        return (int(raw[0]), int(raw[1]))

    @property
    def enemy_spawns(self) -> list[tuple[int, int]]:
        raw = self.metadata.get('enemy_spawns', ((0, 0), (0, 7), (0, 14)))
        return [(int(pt[0]), int(pt[1])) for pt in raw]

    def spawn(self, objects_spec: list[dict[str, Any]] | None = None) -> None:
        """Spawn player entity from manifest ``spawn`` and initialize wave state."""
        self.player_tank = None
        self.enemy_tanks.clear()
        self.bullets.clear()
        self._held_dir = None

        super().spawn(objects_spec)

        if not self.maps:
            return

        keep_progress = bool(self.metadata.get('keep_progress', False))
        if not keep_progress:
            self.score = 0
            self.lives = 3

        self.base_alive = True
        self.game_over = False
        self.won = False
        self._enemies_to_spawn = self.total_enemies
        self._spawn_timer = 0.4

        player_obj = self.entities.get('player_tank')
        if not isinstance(player_obj, TileGameObject):
            r, c = self.player_spawn
            player_obj = self.spawn_entity('player_tank', entity_id='player_tank', row=float(r), col=float(c))

        player_obj.props.update(is_player=True, direction='up', fire_cooldown=0.0)
        self._apply_tank_facing(player_obj, 'up')
        self.player_tank = player_obj

        self._spawn_enemy_tank()
        self._emit_state('reset')

    def _restore_layers_from_metadata(self) -> None:
        layers_cfg = self.metadata.get('layers', {})
        if not isinstance(layers_cfg, dict):
            return
        for lname in ('board', 'canopy'):
            if lname not in self.map.visual_layers:
                continue
            self.map.clear_layer(lname)
            lcfg = layers_cfg.get(lname, {})
            grid = lcfg.get('grid') if 'grid' in lcfg else lcfg.get('data')
            if isinstance(grid, list):
                for r, row_vals in enumerate(grid):
                    if r >= self.map.rows or not isinstance(row_vals, (list, tuple)):
                        continue
                    for c, val in enumerate(row_vals):
                        if c < self.map.cols and val:
                            self.map.set_tile(lname, r, c, int(val))

    def handle_command(self, command: WorldCommand) -> None:
        if isinstance(command, SetPlayerMoveCommand):
            self._held_dir = command.direction
        elif isinstance(command, PlayerFireCommand):
            if self.player_tank is not None and not self.game_over and not self.won:
                self._try_fire(self.player_tank)
        elif isinstance(command, RestartTanksCommand):           
            self.metadata['keep_progress'] = False
            self.clear(maps=False, clear_layers=('board', 'canopy'))
            self._restore_layers_from_metadata()
            self.spawn()

    def update_world(self, dt: float):
        super().update_world(dt)

        if not self.maps or self.game_over or self.won:
            return

        dt_c = min(dt, 0.033)

        if self._enemies_to_spawn > 0 and self.max_active_enemies > len(self.enemy_tanks):
            self._spawn_timer -= dt_c
            if 0.0 >= self._spawn_timer:
                if self._spawn_enemy_tank():
                    self._spawn_timer = 2.6

        if self.player_tank is not None:
            cd = float(self.player_tank.props.get('fire_cooldown', 0.0))
            self.player_tank.props['fire_cooldown'] = max(0.0, cd - dt_c)
            if self._held_dir is not None:
                self._move_tank(self.player_tank, self._held_dir, dt_c)

        for enemy in list(self.enemy_tanks):
            cd = float(enemy.props.get('fire_cooldown', 0.0))
            enemy.props['fire_cooldown'] = max(0.0, cd - dt_c)

            turn_timer = float(enemy.props.get('ai_turn_timer', 0.0)) - dt_c
            enemy.props['ai_turn_timer'] = turn_timer

            cur_dir = str(enemy.props.get('direction', 'down'))
            moved = self._move_tank(enemy, cur_dir, dt_c)
            if not moved or 0.0 >= turn_timer:
                enemy.props['direction'] = self._pick_enemy_direction(enemy)
                enemy.props['ai_turn_timer'] = random.uniform(1.1, 2.6)

            if 0.0 >= float(enemy.props['fire_cooldown']):
                self._try_fire(enemy)

        self._update_bullets(dt_c)

    def _spawn_enemy_tank(self):
        if 0 >= self._enemies_to_spawn:
            return False

        spawns = list(self.enemy_spawns)
        random.shuffle(spawns)
        for sr, sc in spawns:
            if not self._is_rect_blocked(float(sr), float(sc), ignore_obj=None):
                self._enemies_to_spawn -= 1
              
                obj = self.spawn_entity(
                    'enemy_tank',                   
                    row=float(sr),
                    col=float(sc),
                    props={
                        'is_player': False,
                        'direction': 'down',
                        'fire_cooldown': random.uniform(0.5, 1.4),
                        'ai_turn_timer': random.uniform(1.0, 2.2),
                    },
                )
                self._apply_tank_facing(obj, 'down')
                self.enemy_tanks.append(obj)
                return True
        return False

    def _apply_tank_facing(self, obj: TileGameObject, direction: str):
        obj.flip_x = False
        obj.angle = DIR_ANGLES.get(direction, 0.0)

    def _move_tank(self, tank: TileGameObject, direction: str, dt: float):
        tank.props['direction'] = direction
        self._apply_tank_facing(tank, direction)

        dr, dc = DIR_VECTORS[direction]
        step = tank.speed * dt
        new_r = tank.row + dr * step
        new_c = tank.col + dc * step

        if dr != 0:
            aligned_c = round(tank.col)
            if 0.26 >= abs(tank.col - aligned_c) and not self._is_rect_blocked(new_r, float(aligned_c), tank):
                new_c = float(aligned_c)
        elif dc != 0:
            aligned_r = round(tank.row)
            if 0.26 >= abs(tank.row - aligned_r) and not self._is_rect_blocked(float(aligned_r), new_c, tank):
                new_r = float(aligned_r)

        if not self._is_rect_blocked(new_r, new_c, tank):
            tank.row = new_r
            tank.col = new_c
            return True
        return False

    def _is_rect_blocked(self, row: float, col: float, ignore_obj: TileGameObject | None):
        half = 0.40
        cx, cy = col + 0.5, row + 0.5
        left, right = cx - half, cx + half
        top, bottom = cy - half, cy + half

        if not (left >= 0.0 and self.map.cols >= right and top >= 0.0 and self.map.rows >= bottom):
            return True

        min_r = max(0, int(math.floor(top)))
        max_r = min(self.map.rows - 1, int(math.floor(bottom - 1e-5)))
        min_c = max(0, int(math.floor(left)))
        max_c = min(self.map.cols - 1, int(math.floor(right - 1e-5)))

        for r in range(min_r, max_r + 1):
            for c in range(min_c, max_c + 1):
                tile = self.map.get_tile('board', r, c)
                if tile in (TILE_BRICK, TILE_STEEL, TILE_WATER, TILE_BASE, TILE_BASE_DEAD):
                    return True

        all_objs = list(self.enemy_tanks)
        if self.player_tank is not None:
            all_objs.append(self.player_tank)

        for other in all_objs:
            if other is ignore_obj:
                continue
            if not (abs((other.col + 0.5) - cx) >= 0.80 or abs((other.row + 0.5) - cy) >= 0.80):
                return True

        return False
    def _can_step_dir(self, tank: TileGameObject, direction: str):
        dr, dc = DIR_VECTORS[direction]
        probe = 0.25
        test_r = tank.row + dr * probe
        test_c = tank.col + dc * probe
        if dr != 0 and 0.26 >= abs(tank.col - round(tank.col)):
            test_c = float(round(tank.col))
        elif dc != 0 and 0.26 >= abs(tank.row - round(tank.row)):
            test_r = float(round(tank.row))
        return not self._is_rect_blocked(test_r, test_c, tank)

    def _pick_enemy_direction(self, enemy: TileGameObject):
        cur_dir = str(enemy.props.get('direction', 'down'))
        opposite = {'up': 'down', 'down': 'up', 'left': 'right', 'right': 'left'}.get(cur_dir, '')

        open_dirs = [d for d in ('down', 'left', 'right', 'up') if self._can_step_dir(enemy, d)]
        if not open_dirs:
            return opposite or 'down'

        forward_options = [d for d in open_dirs if d != opposite]
        candidates = forward_options if forward_options else open_dirs

        weighted: list[str] = []
        for d in candidates:
            weighted.extend([d, d] if d == 'down' else [d])
        return random.choice(weighted)

    def _try_fire(self, tank: TileGameObject):
        if float(tank.props.get('fire_cooldown', 0.0)) > 0.0:
            return
        is_player = bool(tank.props.get('is_player', False))
        if is_player and sum(1 for b in self.bullets if b.props.get('from_player')) >= 2:
            return

        tank.props['fire_cooldown'] = 0.42 if is_player else 1.15
        direction = str(tank.props.get('direction', 'up'))
        dr, dc = DIR_VECTORS[direction]
        b_row = tank.row + dr * 0.45
        b_col = tank.col + dc * 0.45

       
        b_obj = self.spawn_entity(
            'bullet',
            row=b_row,
            col=b_col,
            props={'from_player': is_player, 'dr': dr, 'dc': dc},
        )
        self._apply_tank_facing(b_obj, direction)
        self.bullets.append(b_obj)

    def _update_bullets(self, dt: float):
        to_remove: set[str] = set()

        for bullet in list(self.bullets):
            if bullet.entity_id in to_remove:
                continue

            dr = int(bullet.props.get('dr', 0))
            dc = int(bullet.props.get('dc', 0))
            from_player = bool(bullet.props.get('from_player', False))

            bullet.row += dr * bullet.speed * dt
            bullet.col += dc * bullet.speed * dt

            cx = bullet.col + 0.5
            cy = bullet.row + 0.5

            if cx >= self.map.cols or cy >= self.map.rows or not (cx >= 0.0 and cy >= 0.0):
                to_remove.add(bullet.entity_id)
                continue

            hit_other_bullet = False
            for other in self.bullets:
                if other is bullet or other.entity_id in to_remove:
                    continue
                if from_player == bool(other.props.get('from_player', False)):
                    continue
                hit, *_ = TileCollisionSystem.check_collision(bullet, other)
                if hit:
                    to_remove.add(bullet.entity_id)
                    to_remove.add(other.entity_id)
                    self.spawn_entity('explosion', row=bullet.row, col=bullet.col, scale=0.8)
                    hit_other_bullet = True
                    break
            if hit_other_bullet:
                continue

            tr, tc = int(math.floor(cy)), int(math.floor(cx))
            tile = self.map.get_tile('board', tr, tc)
            if tile == TILE_BRICK:
                self.map.set_tile('board', tr, tc, TILE_GROUND)
                to_remove.add(bullet.entity_id)
                self.spawn_entity('explosion', row=float(tr), col=float(tc), scale=1.0)
                continue
            if tile == TILE_STEEL:
                to_remove.add(bullet.entity_id)
                self.spawn_entity('explosion', row=bullet.row, col=bullet.col, scale=0.75)
                continue
            if tile == TILE_BASE:
                self.map.set_tile('board', tr, tc, TILE_BASE_DEAD)
                to_remove.add(bullet.entity_id)
                self.spawn_entity('explosion', row=float(tr), col=float(tc), scale=2.2)
                self.base_alive = False
                self.game_over = True
                self._emit_state('base_destroyed')
                self.emit_event(TanksGameOverEvent(won=False, score=self.score))
                break

            if from_player:
                hit_enemy: TileGameObject | None = None
                for enemy in self.enemy_tanks:
                    hit, *_ = TileCollisionSystem.check_collision(bullet, enemy)
                    if hit:
                        hit_enemy = enemy
                        break
                if hit_enemy is not None:
                    to_remove.add(bullet.entity_id)
                    self.spawn_entity('explosion', row=hit_enemy.row, col=hit_enemy.col, scale=1.7)
                    self.remove_entity(hit_enemy.entity_id)
                    self.enemy_tanks.remove(hit_enemy)
                    self.score += 100
                    self._emit_state('enemy_killed')

                    if self._enemies_to_spawn == 0 and not self.enemy_tanks:
                        self.won = True
                        self.emit_event(TanksGameOverEvent(won=True, score=self.score))
                        break
                    continue

            if not from_player and self.player_tank is not None:
                hit, *_ = TileCollisionSystem.check_collision(bullet, self.player_tank)
                if hit:
                    to_remove.add(bullet.entity_id)
                    self.spawn_entity('explosion', row=self.player_tank.row, col=self.player_tank.col, scale=1.8)
                    self.lives = max(0, self.lives - 1)
                    if self.lives == 0:
                        self.remove_entity(self.player_tank.entity_id)
                        self.player_tank = None
                        self.game_over = True
                        self._emit_state('player_dead')
                        self.emit_event(TanksGameOverEvent(won=False, score=self.score))
                        break
                    else:
                        pr, pc = self.player_spawn
                        self.player_tank.row = float(pr)
                        self.player_tank.col = float(pc)
                        self.player_tank.props['direction'] = 'up'
                        self._apply_tank_facing(self.player_tank, 'up')
                        self._emit_state('player_hit')

        for b in list(self.bullets):
            if b.entity_id in to_remove:
                self.remove_entity(b.entity_id)
                self.bullets.remove(b)

    def _emit_state(self, step_event: str):
        rem = self._enemies_to_spawn + len(self.enemy_tanks)
        self.emit_event(
            TanksStateChangedEvent(
                score=self.score,
                lives=self.lives,
                enemies_remaining=rem,
                step_event=step_event,
            )
        )
