from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from game_kit.world.protocols import WorldEvent
from game_kit.world import WorldCommand
from game_kit.worlds.tile.tile_world import TileWorld
from app_games.bomberman.model.bomberman_core import BombermanCore

TILE_GRASS = 0
TILE_HARD_WALL = 1
TILE_SOFT_BLOCK = 2

ICON_EMPTY = 0
ICON_DOOR_OPEN = 1
ICON_DOOR_CLOSED = 2
ICON_BONUS_BOMB = 3
ICON_BONUS_RANGE = 4


@dataclass(frozen=True, slots=True)
class MoveBomberCommand(WorldCommand):
    dr: int = 0
    dc: int = 0


@dataclass(frozen=True, slots=True)
class PlaceBombCommand(WorldCommand):
    pass


@dataclass(frozen=True, slots=True)
class RestartBombermanCommand(WorldCommand):
    pass


@dataclass(frozen=True, slots=True)
class BombermanStateChangedEvent(WorldEvent):
    score: int = 0
    level: int = 1
    enemies_left: int = 0
    max_bombs: int = 1
    blast_range: int = 2
    step_event: str = ''


@dataclass(frozen=True, slots=True)
class BombermanBoomEvent(WorldEvent):
    count: int = 1


@dataclass(frozen=True, slots=True)
class BombermanGameOverEvent(WorldEvent):
    won: bool = False
    score: int = 0
    level: int = 1


class BombermanWorld(TileWorld):
    """Мир Бомбермена с плавным перемещением сущностей и прогрессией уровней."""

    PLAYER_VISUAL_SPEED: float = 6.8   # клеток/сек
    ENEMY_VISUAL_SPEED: float = 2.6    # клеток/сек

    def __init__(
        self,
        manifest: dict[str, Any],
        tileset_name: str = 'bomberman_dark',
    ) -> None:
        super().__init__(team_count=1, selection_enabled=False)
        self.core = BombermanCore(rows=13, cols=15)
        self.player_obj: Any = None
        self.bomb_objs: dict[int, Any] = {}
        self.enemy_objs: dict[int, Any] = {}
        self.flame_objs: dict[tuple[int, int], Any] = {}

        self.build(manifest, default_tileset=tileset_name)

    @staticmethod
    def _step_toward(cur: float, target: float, max_delta: float) -> float:
        diff = target - cur
        if abs(diff) <= max_delta:
            return target
        return cur + (max_delta if diff > 0.0 else -max_delta)

    def spawn(self, objects_spec: list[dict[str, Any]] | None = None) -> None:
        super().spawn(objects_spec)
        if self.map is not None:
            self.core.rows = self.map.rows
            self.core.cols = self.map.cols

        self.bomb_objs.clear()
        self.enemy_objs.clear()
        self.flame_objs.clear()

        self.core.reset(keep_progress=False)
        self._spawn_player()
        self._sync_arena()
        self._sync_entities(0.0)
        self._emit_state('reset')

    def set_tileset(self, tileset_name: str) -> None:
        if self.map is not None:
            self.map.set_tileset(tileset_name)

    def handle_command(self, command: WorldCommand) -> None:
        if isinstance(command, MoveBomberCommand):
            res = self.core.move_player(command.dr, command.dc)
            if res == 'blocked':
                return

            if res == 'win':
                self.core.next_level()
                self.clear(maps=False, clear_layers=('board', 'icons'))
                self.bomb_objs.clear()
                self.enemy_objs.clear()
                self.flame_objs.clear()
                self._spawn_player()
                self._sync_arena()
                self._sync_entities(0.0)
                self._emit_state('next_level')
                return

            self._sync_arena()
            self._emit_state(res)

            if res == 'dead':
                self._sync_entities(0.0)
                self._spawn_blast_fx([self.core.player_pos], scale=1.8)
                self.emit_event(BombermanBoomEvent(count=1))
                self.emit_event(
                    BombermanGameOverEvent(won=False, score=self.core.score, level=self.core.level)
                )

        elif isinstance(command, PlaceBombCommand):
            if self.core.place_bomb():
                self._sync_entities(0.0)

        elif isinstance(command, RestartBombermanCommand):
            self.clear(maps=False, clear_layers=('board', 'icons'))
            self.spawn()

    def update_world(self, dt: float) -> None:
        super().update_world(dt)

        if self.core.game_over or self.core.won:
            return

        prev_enemies = len(self.core.enemies)
        blasted_cells, ev = self.core.step(dt)

        if blasted_cells:
            self._spawn_blast_fx(blasted_cells, scale=1.25)
            self.emit_event(BombermanBoomEvent(count=len(blasted_cells)))
            self._sync_arena()

        if len(self.core.enemies) != prev_enemies or ev:
            self._sync_arena()
            self._emit_state(ev or 'tick')

        if ev == 'dead':
            self._sync_entities(0.0)
            self._spawn_blast_fx([self.core.player_pos], scale=1.8)
            self.emit_event(BombermanBoomEvent(count=1))
            self.emit_event(
                BombermanGameOverEvent(won=False, score=self.core.score, level=self.core.level)
            )
            return

        self._sync_entities(dt)

    def _spawn_player(self) -> None:
        r, c = self.core.player_pos
        self.player_obj = self.spawn_entity('bomberman', row=float(r), col=float(c))

    def _spawn_blast_fx(self, cells: list[tuple[int, int]], scale: float = 1.25) -> None:
        for r, c in cells:
            self.spawn_entity('blast_fx', row=float(r), col=float(c), scale=scale)

    def _sync_arena(self) -> None:
        self.map.clear_layer('board', TILE_GRASS)
        self.map.clear_layer('icons', ICON_EMPTY)

        for r, c in self.core.hard_walls:
            self.map.set_tile('board', r, c, TILE_HARD_WALL)
        for r, c in self.core.soft_blocks:
            self.map.set_tile('board', r, c, TILE_SOFT_BLOCK)

        for (r, c), kind in self.core.bonuses.items():
            if (r, c) not in self.core.soft_blocks:
                self.map.set_tile('icons', r, c, ICON_BONUS_BOMB if kind == 'bomb' else ICON_BONUS_RANGE)

        if self.core.door_pos not in self.core.soft_blocks:
            dr, dc = self.core.door_pos
            self.map.set_tile('icons', dr, dc, ICON_DOOR_OPEN if self.core.is_door_unlocked else ICON_DOOR_CLOSED)

    def _sync_entities(self, dt: float = 0.0) -> None:
        if self.player_obj is not None:
            pr, pc = self.core.player_pos
            self.player_obj.visible = not self.core.game_over
            if dt > 0.0:
                step = self.PLAYER_VISUAL_SPEED * dt
                self.player_obj.row = self._step_toward(self.player_obj.row, float(pr), step)
                self.player_obj.col = self._step_toward(self.player_obj.col, float(pc), step)
            else:
                self.player_obj.row = float(pr)
                self.player_obj.col = float(pc)

        # Бомбы
        active_bombs = {b.uid for b in self.core.bombs}
        for uid in list(self.bomb_objs.keys()):
            if uid not in active_bombs:
                obj = self.bomb_objs.pop(uid)
                self.remove_entity(obj.entity_id)

        for bomb in self.core.bombs:
            if bomb.uid not in self.bomb_objs:
                self.bomb_objs[bomb.uid] = self.spawn_entity('bomb', row=float(bomb.r), col=float(bomb.c))

        # Огонь взрыва
        active_flames = set(self.core.active_flames.keys())
        for pos in list(self.flame_objs.keys()):
            if pos not in active_flames:
                obj = self.flame_objs.pop(pos)
                self.remove_entity(obj.entity_id)

        for r, c in active_flames:
            if (r, c) not in self.flame_objs:
                self.flame_objs[(r, c)] = self.spawn_entity('flame', row=float(r), col=float(c))

        # Враги
        active_enemies = {e.uid for e in self.core.enemies}
        for uid in list(self.enemy_objs.keys()):
            if uid not in active_enemies:
                obj = self.enemy_objs.pop(uid)
                self.remove_entity(obj.entity_id)

        for enemy in self.core.enemies:
            e_obj = self.enemy_objs.get(enemy.uid)
            if e_obj is None:
                e_obj = self.spawn_entity('enemy', row=float(enemy.r), col=float(enemy.c))
                self.enemy_objs[enemy.uid] = e_obj
            if dt > 0.0:
                e_step = self.ENEMY_VISUAL_SPEED * dt
                e_obj.row = self._step_toward(e_obj.row, float(enemy.r), e_step)
                e_obj.col = self._step_toward(e_obj.col, float(enemy.c), e_step)
            else:
                e_obj.row = float(enemy.r)
                e_obj.col = float(enemy.c)

    def _emit_state(self, step_event: str) -> None:
        self.emit_event(
            BombermanStateChangedEvent(
                score=self.core.score,
                level=self.core.level,
                enemies_left=len(self.core.enemies),
                max_bombs=self.core.max_bombs,
                blast_range=self.core.blast_range,
                step_event=step_event,
            )
        )
