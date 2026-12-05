from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from game_engine.protocols import WorldEvent
from game_engine.world import WorldCommand
from game_engine.worlds.tile.tile_object import TileGameObject
from game_engine.worlds.tile.tile_world import TileWorld
from model.pacman_core import PacmanCore

TILE_FLOOR = 0
TILE_WALL = 1

ICON_EMPTY = 0
ICON_DOT = 1
ICON_ENERGIZER = 2


# ------------------------------------------------------------------ #
#  Команды (ViewModel -> World)
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class SetDirectionCommand(WorldCommand):
    direction: str = ''


@dataclass(frozen=True, slots=True)
class RestartPacmanCommand(WorldCommand):
    pass


# ------------------------------------------------------------------ #
#  События (World -> ViewModel)
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class PacmanStateChangedEvent(WorldEvent):
    score: int = 0
    lives: int = 0
    fright_ticks: int = 0
    step_event: str = ''


@dataclass(frozen=True, slots=True)
class PacmanExplosionEvent(WorldEvent):
    row: int = 0
    col: int = 0


@dataclass(frozen=True, slots=True)
class PacmanGameOverEvent(WorldEvent):
    won: bool = False
    score: int = 0


# ------------------------------------------------------------------ #
#  Игровой мир Pac-Man
# ------------------------------------------------------------------ #


class PacmanWorld(TileWorld):
    """Автономный игровой мир Pac-Man поверх TileWorld."""

    STEP_INTERVAL: float = 0.20

    def __init__(self, tileset_spec: dict[str, Any] | None = None) -> None:
        self.core = PacmanCore()
        self._init_tileset = tileset_spec
        self._step_accum: float = 0.0
        self._explosion_seq: int = 0
        self.pacman_obj: TileGameObject | None = None
        self.ghost_objs: list[TileGameObject] = []

        super().__init__(
            team_count=1,
            selection_enabled=False,
            auto_initialize=True,
        )

    def first_build_map(self) -> None:
        tmap = self.build_map(
            'pacman_maze',
            rows=self.core.rows,
            cols=self.core.cols,
            fog_enabled=False,
            hazards_enabled=False,
            default_move_cost=None,
            set_active=True,
        )
        tmap.add_visual_layer('board', z_index=0, default=TILE_FLOOR)
        tmap.add_visual_layer('icons', z_index=1, default=ICON_EMPTY)

        if self._init_tileset is not None:
            self.apply_tileset_spec(self._init_tileset)

        tmap.clear_layer('board')
        tmap.set_cells('board', self.core.walls, TILE_WALL)

    def on_reset(self) -> None:
        self._step_accum = 0.0
        self.ghost_objs.clear()
        self.pacman_obj = None

    def first_spawn(self) -> None:
        self._step_accum = 0.0
        self.ghost_objs.clear()
        self.core.reset()

        self._spawn_actors()
        self._sync_board_and_actors()
        self.emit_event(
            PacmanStateChangedEvent(
                score=self.core.score,
                lives=self.core.lives,
                fright_ticks=0,
                step_event='reset',
            )
        )

    def apply_tileset_spec(self, spec: dict[str, Any]) -> None:
        self._init_tileset = spec
        ts_cfg = spec.get('tileset', spec)
        for layer_name, raw_tiles in ts_cfg.get('layers', {}).items():
            if layer_name in self.map.visual_layers and isinstance(raw_tiles, dict):
                tiles = {int(tid): val for tid, val in raw_tiles.items()}
                self.map.set_layer_tileset(layer_name, tiles)

    def handle_command(self, command: WorldCommand) -> None:
        if isinstance(command, SetDirectionCommand):
            self.core.set_direction(command.direction)
        elif isinstance(command, RestartPacmanCommand):
            self.reset_world()

    def update(self, dt: float) -> None:
        super().update(dt)

        if self.core.game_over or self.core.won:
            return

        self._step_accum += dt
        if self._step_accum < self.STEP_INTERVAL:
            return
        self._step_accum %= self.STEP_INTERVAL

        prev_player = self.core.player
        step_ev = self.core.step()

        if step_ev in ('hit', 'over'):
            self._spawn_boom(*prev_player)
            self._sync_board_and_actors()
            self.emit_event(PacmanExplosionEvent(row=prev_player[0], col=prev_player[1]))
        else:
            self._sync_board_and_actors()

        self.emit_event(
            PacmanStateChangedEvent(
                score=self.core.score,
                lives=self.core.lives,
                fright_ticks=self.core.fright_ticks,
                step_event=step_ev,
            )
        )

        if step_ev in ('win', 'over'):
            self.emit_event(
                PacmanGameOverEvent(
                    won=(step_ev == 'win'),
                    score=self.core.score,
                )
            )

    # ------------------------------------------------------------------ #
    #  Внутренние методы синхронизации карты и акторов
    # ------------------------------------------------------------------ #

    def _spawn_actors(self) -> None:
        pr, pc = self.core.player
        self.pacman_obj = TileGameObject(
            entity_id='pacman',
            kind='pacman',
            row=float(pr),
            col=float(pc),
            scale=0.88,
            show_route=False,
            tint_color=(1.00, 0.88, 0.10, 1.0),
            assets={'default': 'mdi:pac-man'},
        )
        self.spawn(self.pacman_obj)

        for idx, ghost in enumerate(self.core.ghosts):
            g_obj = TileGameObject(
                entity_id=f'ghost_{idx}',
                kind='ghost',
                row=float(ghost.row),
                col=float(ghost.col),
                scale=0.85,
                show_route=False,
                tint_color=ghost.color,
                assets={'default': 'mdi:ghost'},
            )
            self.spawn(g_obj)
            self.ghost_objs.append(g_obj)

    def _spawn_boom(self, row: int, col: int) -> None:
        self._explosion_seq += 1
        boom = TileGameObject(
            entity_id=f'boom_{self._explosion_seq}',
            kind='explosion',
            is_effect=True,
            row=float(row),
            col=float(col),
            scale=2.2,
            assets={'boom': 'explosion'},
            initial_state='boom',
        )
        self.spawn(boom)

    def _sync_board_and_actors(self) -> None:
        self.map.clear_layer('icons')
        if self.core.dots:
            self.map.set_cells('icons', self.core.dots, ICON_DOT)
        if self.core.energizers:
            self.map.set_cells('icons', self.core.energizers, ICON_ENERGIZER)

        if self.pacman_obj is not None:
            pr, pc = self.core.player
            self.pacman_obj.teleport(pr, pc)

            d = self.core.direction
            if d == 'left':
                self.pacman_obj.flip_x, self.pacman_obj.angle = True, 0.0
            elif d == 'right':
                self.pacman_obj.flip_x, self.pacman_obj.angle = False, 0.0
            elif d == 'up':
                self.pacman_obj.flip_x, self.pacman_obj.angle = False, 90.0
            elif d == 'down':
                self.pacman_obj.flip_x, self.pacman_obj.angle = False, -90.0

        scared = self.core.fright_ticks > 0
        for ghost, g_obj in zip(self.core.ghosts, self.ghost_objs):
            g_obj.tint_color = (0.30, 0.45, 1.00, 1.0) if scared else ghost.color
            g_obj.teleport(ghost.row, ghost.col)
