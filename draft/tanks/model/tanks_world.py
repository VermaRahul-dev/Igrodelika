from __future__ import annotations

from dataclasses import dataclass
import math
import random
from typing import Any

from game_engine.protocols import WorldEvent
from game_engine.world import WorldCommand
from game_engine.worlds.tile.tile_collision import TileCollisionSystem
from game_engine.worlds.tile.tile_object import TileGameObject
from game_engine.worlds.tile.tile_world import TileWorld

TILE_GROUND = 0
TILE_BRICK = 1
TILE_STEEL = 2
TILE_WATER = 3
TILE_BASE = 4
TILE_BASE_DEAD = 5

CANOPY_NONE = 0
CANOPY_FOREST = 1

# Арена 15x15:
# '#' — кирпич, '@' — бетон, '~' — вода, '%' — кусты (поверх танков), 'B' — штаб
ARENA_LAYOUT: tuple[str, ...] = (
    '. . . . . . . . . . . . . . .',
    '. # # . # # . @ . # # . # # .',
    '. # # . # # . # . # # . # # .',
    '. # # . % % . # . % % . # # .',
    '. . . . % % . . . % % . . . .',
    '# # . @ @ . # # # . @ @ . # #',
    '~ ~ . % % . . . . . % % . ~ ~',
    '. . . # # . # # # . # # . . .',
    '. # # # # . . . . . # # # # .',
    '. # # . . . # # # . . . # # .',
    '. . . . # # . . . # # . . . .',
    '. # # . # . . . . . # . # # .',
    '. # # . . . # # # . . . # # .',
    '. . . . . . # B # . . . . . .',
    '. . . . . . # # # . . . . . .',
)

DIR_VECTORS: dict[str, tuple[int, int]] = {
    'up': (-1, 0),
    'down': (1, 0),
    'left': (0, -1),
    'right': (0, 1),
}

# Иконка mdi:tank по умолчанию смотрит вправо (0°)
DIR_ANGLES: dict[str, float] = {
    'right': 0.0,
    'up': 90.0,
    'left': 180.0,
    'down': 270.0,
}


@dataclass
class TankActor:
    obj: TileGameObject
    is_player: bool
    direction: str = 'up'
    speed: float = 4.2
    fire_cooldown: float = 0.0
    ai_turn_timer: float = 0.0
    hp: int = 1


@dataclass
class BulletActor:
    obj: TileGameObject
    from_player: bool
    dr: int
    dc: int
    speed: float = 11.5


# ------------------------------------------------------------------ #
#  Команды и События
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class SetPlayerMoveCommand(WorldCommand):
    direction: str | None = None  # 'up' | 'down' | 'left' | 'right' | None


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
    enemies_remaining: int = 12
    step_event: str = ''


@dataclass(frozen=True, slots=True)
class TanksBoomEvent(WorldEvent):
    big: bool = False


@dataclass(frozen=True, slots=True)
class TanksGameOverEvent(WorldEvent):
    won: bool = False
    score: int = 0


# ------------------------------------------------------------------ #
#  Игровой мир «Танчики» (вся логика и физика внутри TileWorld)
# ------------------------------------------------------------------ #


class TanksWorld(TileWorld):
    """Автономный мир Battle City поверх TileWorld и TileCollisionSystem."""

    TOTAL_ENEMIES: int = 12
    MAX_ACTIVE_ENEMIES: int = 4
    ENEMY_SPAWNS: tuple[tuple[int, int], ...] = ((0, 0), (0, 7), (0, 14))
    PLAYER_SPAWN: tuple[int, int] = (14, 4)

    def __init__(self, tileset_spec: dict[str, Any] | None = None) -> None:
        self._init_tileset = tileset_spec
        self.rows = len(ARENA_LAYOUT)
        self.cols = len(ARENA_LAYOUT[0].split())

        self.player_tank: TankActor | None = None
        self.enemy_tanks: list[TankActor] = []
        self.bullets: list[BulletActor] = []

        self._held_dir: str | None = None
        self._spawn_timer: float = 0.5
        self._enemies_to_spawn: int = self.TOTAL_ENEMIES
        self._uid_seq: int = 0

        self.score: int = 0
        self.lives: int = 3
        self.base_alive: bool = True
        self.game_over: bool = False
        self.won: bool = False

        super().__init__(
            team_count=2,
            selection_enabled=False,
            auto_initialize=True,
        )

    def _next_id(self, prefix: str) -> str:
        self._uid_seq += 1
        return f'{prefix}_{self._uid_seq}'

    def first_build_map(self) -> None:
        tmap = self.build_map(
            'tanks_arena',
            rows=self.rows,
            cols=self.cols,
            fog_enabled=False,
            hazards_enabled=False,
            default_move_cost=None,
            set_active=True,
        )
        tmap.add_visual_layer('board', z_index=0, default=TILE_GROUND)
        tmap.add_visual_layer('canopy', z_index=3, default=CANOPY_NONE)
        if self._init_tileset is not None:
            self.apply_tileset_spec(self._init_tileset)

    def on_reset(self) -> None:
        self.player_tank = None
        self.enemy_tanks.clear()
        self.bullets.clear()
        self._held_dir = None

    def first_spawn(self) -> None:
        self.score = 0
        self.lives = 3
        self.base_alive = True
        self.game_over = False
        self.won = False
        self._enemies_to_spawn = self.TOTAL_ENEMIES
        self._spawn_timer = 0.4

        self._load_arena_tiles()
        self._spawn_player_tank()
        self._spawn_enemy_tank()
        self._emit_state('reset')

    def apply_tileset_spec(self, spec: dict[str, Any]) -> None:
        self._init_tileset = spec
        ts_cfg = spec.get('tileset', spec)
        for layer_name, raw_tiles in ts_cfg.get('layers', {}).items():
            if layer_name in self.map.visual_layers and isinstance(raw_tiles, dict):
                tiles = {int(tid): val for tid, val in raw_tiles.items()}
                self.map.set_layer_tileset(layer_name, tiles)

    def handle_command(self, command: WorldCommand) -> None:
        if isinstance(command, SetPlayerMoveCommand):
            self._held_dir = command.direction
        elif isinstance(command, PlayerFireCommand):
            if self.player_tank is not None and not self.game_over and not self.won:
                self._try_fire(self.player_tank)
        elif isinstance(command, RestartTanksCommand):
            self.reset_world(clear_layers=('board', 'canopy'))

    def update_world(self, dt: float) -> None:
        super().update_world(dt)

        if self.game_over or self.won:
            return

        dt_c = min(dt, 0.033)

        # 1. Спавн новых врагов из резерва
        if self._enemies_to_spawn > 0 and len(self.enemy_tanks) < self.MAX_ACTIVE_ENEMIES:
            self._spawn_timer -= dt_c
            if self._spawn_timer <= 0.0:
                if self._spawn_enemy_tank():
                    self._spawn_timer = 2.6

        # 2. Управление танком игрока
        if self.player_tank is not None:
            self.player_tank.fire_cooldown = max(0.0, self.player_tank.fire_cooldown - dt_c)
            if self._held_dir is not None:
                self._move_tank(self.player_tank, self._held_dir, dt_c)

        # 3. ИИ вражеских танков
        for enemy in list(self.enemy_tanks):
            enemy.fire_cooldown = max(0.0, enemy.fire_cooldown - dt_c)
            enemy.ai_turn_timer -= dt_c

            moved = self._move_tank(enemy, enemy.direction, dt_c)
            if not moved or enemy.ai_turn_timer <= 0.0:
                enemy.direction = self._pick_enemy_direction(enemy)
                enemy.ai_turn_timer = random.uniform(1.1, 2.6)

            if enemy.fire_cooldown <= 0.0:
                self._try_fire(enemy)

        # 4. Полёт снарядов и коллизии
        self._update_bullets(dt_c)

    # ------------------------------------------------------------------ #
    #  Внутренние методы физики, стрельбы и карты
    # ------------------------------------------------------------------ #

    def _load_arena_tiles(self) -> None:
        self.map.clear_layer('board')
        self.map.clear_layer('canopy')
        for r, line in enumerate(ARENA_LAYOUT):
            for c, ch in enumerate(line.split()):
                if ch == '#':
                    self.map.set_tile('board', r, c, TILE_BRICK)
                elif ch == '@':
                    self.map.set_tile('board', r, c, TILE_STEEL)
                elif ch == '~':
                    self.map.set_tile('board', r, c, TILE_WATER)
                elif ch == 'B':
                    self.map.set_tile('board', r, c, TILE_BASE)
                elif ch == '%':
                    self.map.set_tile('canopy', r, c, CANOPY_FOREST)

    def _spawn_player_tank(self) -> None:
        r, c = self.PLAYER_SPAWN
        obj = TileGameObject(
            entity_id='player_tank',
            kind='tank',
            team=0,
            bound_type='rect',
            bound_value=(0.40, 0.40),
            row=float(r),
            col=float(c),
            scale=0.84,
            show_route=False,
            tint_color=(0.98, 0.82, 0.18, 1.0),
            assets={'default': 'mdi:tank'},
        )
        self._apply_tank_facing(obj, 'up')
        
        self.spawn(obj)
        self.player_tank = TankActor(obj=obj, is_player=True, direction='up', speed=4.6)

    def _spawn_enemy_tank(self) -> bool:
        if self._enemies_to_spawn <= 0:
            return False

        spawns = list(self.ENEMY_SPAWNS)
        random.shuffle(spawns)
        for sr, sc in spawns:
            if not self._is_rect_blocked(float(sr), float(sc), ignore_obj=None):
                self._enemies_to_spawn -= 1
                obj = TileGameObject(
                    entity_id=self._next_id('enemy'),
                    kind='tank',
                    team=1,
                    bound_type='rect',
                    bound_value=(0.40, 0.40),
                    row=float(sr),
                    col=float(sc),
                    scale=0.84,
                    show_route=False,
                    tint_color=(0.92, 0.28, 0.34, 1.0),
                    assets={'default': 'mdi:tank'},
                )
                self._apply_tank_facing(obj, 'down')

                self.spawn(obj)
                self.enemy_tanks.append(
                    TankActor(
                        obj=obj,
                        is_player=False,
                        direction='down',
                        speed=3.4,
                        fire_cooldown=random.uniform(0.5, 1.4),
                        ai_turn_timer=random.uniform(1.0, 2.2),
                    )
                )
                return True
        return False


    def _apply_tank_facing(self, obj: TileGameObject, direction: str):
        dr, dc = DIR_VECTORS[direction]
        if hasattr(obj, 'face_towards'):
            obj.face_towards(dr, dc)
        elif hasattr(obj, 'facing'):
            obj.facing = (dr, dc)
        if hasattr(obj, 'flip_x') and direction in ('left', 'right'):
            obj.flip_x = (direction == 'left')

    def _move_tank(self, tank: TankActor, direction: str, dt: float) -> bool:
        tank.direction = direction
        self._apply_tank_facing(tank.obj, direction)

        dr, dc = DIR_VECTORS[direction]
        step = tank.speed * dt
        new_r = tank.obj.row + dr * step
        new_c = tank.obj.col + dc * step

        # Мягкое выравнивание по сетке (corner assist), чтобы танк не цеплялся за углы проходов
        if dr != 0:
            aligned_c = round(tank.obj.col)
            if abs(tank.obj.col - aligned_c) <= 0.26 and not self._is_rect_blocked(new_r, float(aligned_c), tank.obj):
                new_c = float(aligned_c)
        elif dc != 0:
            aligned_r = round(tank.obj.row)
            if abs(tank.obj.row - aligned_r) <= 0.26 and not self._is_rect_blocked(float(aligned_r), new_c, tank.obj):
                new_r = float(aligned_r)

        if not self._is_rect_blocked(new_r, new_c, tank.obj):
            tank.obj.row = new_r
            tank.obj.col = new_c
            return True
        return False

    def _is_rect_blocked(self, row: float, col: float, ignore_obj: TileGameObject | None) -> bool:
        half = 0.40
        cx, cy = col + 0.5, row + 0.5
        left, right = cx - half, cx + half
        top, bottom = cy - half, cy + half

        if left < 0.0 or right > self.cols or top < 0.0 or bottom > self.rows:
            return True

        min_r = max(0, int(math.floor(top)))
        max_r = min(self.rows - 1, int(math.floor(bottom - 1e-5)))
        min_c = max(0, int(math.floor(left)))
        max_c = min(self.cols - 1, int(math.floor(right - 1e-5)))

        for r in range(min_r, max_r + 1):
            for c in range(min_c, max_c + 1):
                tile = self.map.get_tile('board', r, c)
                if tile in (TILE_BRICK, TILE_STEEL, TILE_WATER, TILE_BASE, TILE_BASE_DEAD):
                    return True

        # Проверка столкновения с другими танками
        all_objs = [t.obj for t in self.enemy_tanks]
        if self.player_tank is not None:
            all_objs.append(self.player_tank.obj)

        for other in all_objs:
            if other is ignore_obj:
                continue
            if abs((other.col + 0.5) - cx) < 0.80 and abs((other.row + 0.5) - cy) < 0.80:
                return True

        return False

    def _pick_enemy_direction(self, enemy: TankActor) -> str:
        # 55% шанс повернуть в сторону штаба или игрока
        choices = ['down', 'left', 'right', 'up']
        if random.random() < 0.55:
            return random.choice(('down', 'down', 'left', 'right'))
        random.shuffle(choices)
        return choices[0]

    def _try_fire(self, tank: TankActor) -> None:
        if tank.fire_cooldown > 0.0:
            return
        # Не даём игроку спамить больше 2 пуль в воздухе одновременно
        if tank.is_player and sum(1 for b in self.bullets if b.from_player) >= 2:
            return

        tank.fire_cooldown = 0.42 if tank.is_player else 1.15
        dr, dc = DIR_VECTORS[tank.direction]
        b_row = tank.obj.row + dr * 0.45
        b_col = tank.obj.col + dc * 0.45

        b_obj = TileGameObject(
            entity_id=self._next_id('bullet'),
            kind='bullet',
            bound_type='circle',
            bound_value=0.14,
            row=b_row,
            col=b_col,
            scale=0.34,
            show_route=False,
            tint_color=(1.0, 0.95, 0.45, 1.0) if tank.is_player else (1.0, 0.45, 0.40, 1.0),
            assets={'default': 'mdi:circle'},
        )
        self.spawn(b_obj)
        self.bullets.append(BulletActor(obj=b_obj, from_player=tank.is_player, dr=dr, dc=dc))

    def _update_bullets(self, dt: float):
        to_remove: set[str] = set()

        for bullet in list(self.bullets):
            if bullet.obj.entity_id in to_remove:
                continue

            bullet.obj.row += bullet.dr * bullet.speed * dt
            bullet.obj.col += bullet.dc * bullet.speed * dt

            cx = bullet.obj.col + 0.5
            cy = bullet.obj.row + 0.5

            # 1. Вылет за границы арены
            if cx >= self.cols or cy >= self.rows or not (cx >= 0.0 and cy >= 0.0):
                to_remove.add(bullet.obj.entity_id)
                continue

            # 2. Столкновение двух встречных пуль через TileCollisionSystem
            hit_other_bullet = False
            for other in self.bullets:
                if other is bullet or other.obj.entity_id in to_remove:
                    continue
                if bullet.from_player == other.from_player:
                    continue
                hit, *_ = TileCollisionSystem.check_collision(bullet.obj, other.obj)
                if hit:
                    to_remove.add(bullet.obj.entity_id)
                    to_remove.add(other.obj.entity_id)
                    self._spawn_boom(bullet.obj.row, bullet.obj.col, scale=0.8)
                    hit_other_bullet = True
                    break
            if hit_other_bullet:
                continue

            # 3. Попадание в тайлы карты (вода пропускает пули!)
            tr, tc = int(math.floor(cy)), int(math.floor(cx))
            tile = self.map.get_tile('board', tr, tc)
            if tile == TILE_BRICK:
                self.map.set_tile('board', tr, tc, TILE_GROUND)
                to_remove.add(bullet.obj.entity_id)
                self._spawn_boom(float(tr), float(tc), scale=1.0)
                self.emit_event(TanksBoomEvent(big=False))
                continue
            if tile == TILE_STEEL:
                to_remove.add(bullet.obj.entity_id)
                self._spawn_boom(bullet.obj.row, bullet.obj.col, scale=0.75)
                continue
            if tile == TILE_BASE:
                self.map.set_tile('board', tr, tc, TILE_BASE_DEAD)
                to_remove.add(bullet.obj.entity_id)
                self._spawn_boom(float(tr), float(tc), scale=2.2)
                self.emit_event(TanksBoomEvent(big=True))
                self.base_alive = False
                self.game_over = True
                self._emit_state('base_destroyed')
                self.emit_event(TanksGameOverEvent(won=False, score=self.score))
                break

            # 4. Попадание снарядов игрока во вражеские танки
            if bullet.from_player:
                hit_enemy: TankActor | None = None
                for enemy in self.enemy_tanks:
                    hit, *_ = TileCollisionSystem.check_collision(bullet.obj, enemy.obj)
                    if hit:
                        hit_enemy = enemy
                        break
                if hit_enemy is not None:
                    to_remove.add(bullet.obj.entity_id)
                    self._spawn_boom(hit_enemy.obj.row, hit_enemy.obj.col, scale=1.7)
                    self.emit_event(TanksBoomEvent(big=True))
                    self.despawn(hit_enemy.obj.entity_id)
                    self.enemy_tanks.remove(hit_enemy)
                    self.score += 100
                    self._emit_state('enemy_killed')

                    if self._enemies_to_spawn == 0 and not self.enemy_tanks:
                        self.won = True
                        self.emit_event(TanksGameOverEvent(won=True, score=self.score))
                        break
                    continue

            # 5. Попадание вражеского снаряда в игрока
            if not bullet.from_player and self.player_tank is not None:
                hit, *_ = TileCollisionSystem.check_collision(bullet.obj, self.player_tank.obj)
                if hit:
                    to_remove.add(bullet.obj.entity_id)
                    self._spawn_boom(self.player_tank.obj.row, self.player_tank.obj.col, scale=1.8)
                    self.emit_event(TanksBoomEvent(big=True))
                    self.lives = max(0, self.lives - 1)
                    if self.lives == 0:
                        self.despawn(self.player_tank.obj.entity_id)
                        self.player_tank = None
                        self.game_over = True
                        self._emit_state('player_dead')
                        self.emit_event(TanksGameOverEvent(won=False, score=self.score))
                        break
                    else:
                        self.player_tank.obj.row = float(self.PLAYER_SPAWN[0])
                        self.player_tank.obj.col = float(self.PLAYER_SPAWN[1])
                        self.player_tank.direction = 'up'
                        self._apply_tank_facing(self.player_tank.obj, 'up')
                        self._emit_state('player_hit')

        for b in list(self.bullets):
            if b.obj.entity_id in to_remove:
                self.despawn(b.obj.entity_id)
                self.bullets.remove(b)

    def _spawn_boom(self, row: float, col: float, scale: float = 1.4):
        boom = TileGameObject(
            entity_id=self._next_id('boom'),
            kind='explosion',
            is_effect=True,
            row=row,
            col=col,
            scale=scale,
            assets={'boom': 'explosion'},
            initial_state='boom',
        )
        self.spawn(boom)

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
