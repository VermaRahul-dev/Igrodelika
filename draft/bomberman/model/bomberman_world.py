from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from game_engine.protocols import WorldEvent
from game_engine.world import WorldCommand
from game_engine.worlds.tile.tile_object import TileGameObject
from game_engine.worlds.tile.tile_world import TileWorld
from model.bomberman_core import BombermanCore

TILE_GRASS = 0
TILE_HARD_WALL = 1
TILE_SOFT_BLOCK = 2

ICON_EMPTY = 0
ICON_DOOR_OPEN = 1
ICON_DOOR_CLOSED = 2
ICON_BONUS_BOMB = 3
ICON_BONUS_RANGE = 4


# ------------------------------------------------------------------ #
#  Команды и События
# ------------------------------------------------------------------ #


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


# ------------------------------------------------------------------ #
#  Игровой мир Бомбермена
# ------------------------------------------------------------------ #


class BombermanWorld(TileWorld):
    """Автономный мир Бомбермена поверх TileWorld."""

    def __init__(self, tileset_spec: dict[str, Any] | None = None) -> None:
        self.core = BombermanCore(rows=13, cols=15)
        self._init_tileset = tileset_spec
        self._fx_seq: int = 0

        self.player_obj: TileGameObject | None = None
        self.bomb_objs: dict[int, TileGameObject] = {}
        self.enemy_objs: dict[int, TileGameObject] = {}

        super().__init__(
            team_count=1,
            selection_enabled=False,
            auto_initialize=True,
        )

    def first_build_map(self) -> None:
        tmap = self.build_map(
            'bomberman_arena',
            rows=self.core.rows,
            cols=self.core.cols,
            fog_enabled=False,
            hazards_enabled=False,
            default_move_cost=None,
            set_active=True,
        )
        tmap.add_visual_layer('board', z_index=0, default=TILE_GRASS)
        tmap.add_visual_layer('icons', z_index=1, default=ICON_EMPTY)
        if self._init_tileset is not None:
            self.apply_tileset_spec(self._init_tileset)

    def on_reset(self) -> None:
        self.bomb_objs.clear()
        self.enemy_objs.clear()

    def first_spawn(self) -> None:
        self.core.reset()
        self._spawn_player()
        self._sync_arena()
        self._sync_entities()
        self._emit_state('reset')

    def apply_tileset_spec(self, spec: dict[str, Any]) -> None:
        self._init_tileset = spec
        ts_cfg = spec.get('tileset', spec)
        for layer_name, raw_tiles in ts_cfg.get('layers', {}).items():
            if layer_name in self.map.visual_layers and isinstance(raw_tiles, dict):
                tiles = {int(tid): val for tid, val in raw_tiles.items()}
                self.map.set_layer_tileset(layer_name, tiles)

    def handle_command(self, command: WorldCommand) -> None:
        if isinstance(command, MoveBomberCommand):
            res = self.core.move_player(command.dr, command.dc)
            if res != 'blocked':
                self._sync_arena()
                self._sync_entities()
                self._emit_state(res)
                if res == 'dead':
                    self._spawn_blast_fx([self.core.player_pos], scale=1.8)
                    self.emit_event(BombermanBoomEvent(count=1))
                    self.emit_event(BombermanGameOverEvent(won=False, score=self.core.score))
                elif res == 'win':
                    self.emit_event(BombermanGameOverEvent(won=True, score=self.core.score))
        elif isinstance(command, PlaceBombCommand):
            if self.core.place_bomb():
                self._sync_entities()
        elif isinstance(command, RestartBombermanCommand):
            self.reset_world(clear_layers=('board', 'icons'))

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
            self._sync_entities()
            self._emit_state(ev or 'tick')

        if ev == 'dead':
            self._spawn_blast_fx([self.core.player_pos], scale=1.8)
            self.emit_event(BombermanBoomEvent(count=1))
            self.emit_event(BombermanGameOverEvent(won=False, score=self.core.score))

        self._sync_entities()

    # ------------------------------------------------------------------ #
    #  Внутренние методы синхронизации
    # ------------------------------------------------------------------ #

    def _spawn_player(self) -> None:
        r, c = self.core.player_pos
        self.player_obj = TileGameObject(
            entity_id='bomber',
            kind='player',
            row=float(r),
            col=float(c),
            scale=0.82,
            show_route=False,
            tint_color=(0.20, 0.85, 0.98, 1.0),
            assets={'default': 'mdi:account-cowboy-hat'},
        )
        self.spawn(self.player_obj)

    def _spawn_blast_fx(self, cells: list[tuple[int, int]], scale: float = 1.25) -> None:
        for r, c in cells:
            self._fx_seq += 1
            boom = TileGameObject(
                entity_id=f'bm_fx_{self._fx_seq}',
                kind='explosion',
                is_effect=True,
                row=float(r),
                col=float(c),
                scale=scale,
                assets={'boom': 'explosion'},
                initial_state='boom',
            )
            self.spawn(boom)

    def _sync_arena(self) -> None:
        self.map.clear_layer('board')
        self.map.clear_layer('icons')

        for r, c in self.core.hard_walls:
            self.map.set_tile('board', r, c, TILE_HARD_WALL)
        for r, c in self.core.soft_blocks:
            self.map.set_tile('board', r, c, TILE_SOFT_BLOCK)

        # Открытые бонусы и дверь (под ящиками не видны, пока ящик не взорван)
        for (r, c), kind in self.core.bonuses.items():
            if (r, c) not in self.core.soft_blocks:
                self.map.set_tile('icons', r, c, ICON_BONUS_BOMB if kind == 'bomb' else ICON_BONUS_RANGE)

        if self.core.door_pos not in self.core.soft_blocks:
            dr, dc = self.core.door_pos
            self.map.set_tile('icons', dr, dc, ICON_DOOR_OPEN if self.core.is_door_unlocked else ICON_DOOR_CLOSED)

    def _sync_entities(self) -> None:
        if self.player_obj is not None:
            pr, pc = self.core.player_pos
            self.player_obj.row = float(pr)
            self.player_obj.col = float(pc)
            self.player_obj.visible = not self.core.game_over

        # Бомбы
        active_bombs = {b.uid for b in self.core.bombs}
        for uid in list(self.bomb_objs.keys()):
            if uid not in active_bombs:
                self.despawn(f'bomb_{uid}')
                del self.bomb_objs[uid]

        for bomb in self.core.bombs:
            b_obj = self.bomb_objs.get(bomb.uid)
            if b_obj is None:
                b_obj = TileGameObject(
                    entity_id=f'bomb_{bomb.uid}',
                    kind='bomb',
                    row=float(bomb.r),
                    col=float(bomb.c),
                    scale=0.80,
                    show_route=False,
                    tint_color=(0.98, 0.78, 0.18, 1.0),
                    assets={'default': 'mdi:bomb'},
                )
                self.bomb_objs[bomb.uid] = b_obj
                self.spawn(b_obj)
            # Лёгкая пульсация перед взрывом
            b_obj.scale = 0.88 if int(bomb.timer * 8) % 2 == 0 else 0.72

        # Враги
        active_enemies = {e.uid for e in self.core.enemies}
        for uid in list(self.enemy_objs.keys()):
            if uid not in active_enemies:
                self.despawn(f'enemy_{uid}')
                del self.enemy_objs[uid]

        for enemy in self.core.enemies:
            e_obj = self.enemy_objs.get(enemy.uid)
            if e_obj is None:
                e_obj = TileGameObject(
                    entity_id=f'enemy_{enemy.uid}',
                    kind='enemy',
                    row=float(enemy.r),
                    col=float(enemy.c),
                    scale=0.82,
                    show_route=False,
                    tint_color=(0.95, 0.28, 0.36, 1.0),
                    assets={'default': 'mdi:ghost'},
                )
                self.enemy_objs[enemy.uid] = e_obj
                self.spawn(e_obj)
            e_obj.row = float(enemy.r)
            e_obj.col = float(enemy.c)

    def _emit_state(self, step_event: str) -> None:
        self.emit_event(
            BombermanStateChangedEvent(
                score=self.core.score,
                enemies_left=len(self.core.enemies),
                max_bombs=self.core.max_bombs,
                blast_range=self.core.blast_range,
                step_event=step_event,
            )
        )
