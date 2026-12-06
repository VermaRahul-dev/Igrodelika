from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from game_engine.protocols import WorldEvent
from game_engine.world import WorldCommand
from game_engine.worlds.tile.tile_object import TileGameObject
from game_engine.worlds.tile.tile_world import TileWorld
from app_games.pacman.model.pacman_core import PacmanCore

TILE_FLOOR = 0
TILE_WALL = 1

ICON_EMPTY = 0
ICON_DOT = 1
ICON_ENERGIZER = 2


# ------------------------------------------------------------------ #
#  Commands (ViewModel -> World)
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class SetDirectionCommand(WorldCommand):
    """Queue a movement direction change for Pac-Man."""

    direction: str = ''


@dataclass(frozen=True, slots=True)
class RestartPacmanCommand(WorldCommand):
    """Reset the current Pac-Man level without rebuilding the maze map."""


# ------------------------------------------------------------------ #
#  Events (World -> ViewModel)
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class PacmanStateChangedEvent(WorldEvent):
    """Emitted whenever score, lives, fright timer, or step outcome changes."""

    score: int = 0
    lives: int = 0
    fright_ticks: int = 0
    step_event: str = ''


@dataclass(frozen=True, slots=True)
class PacmanExplosionEvent(WorldEvent):
    """Emitted when Pac-Man collides with a ghost at ``(row, col)``."""

    row: int = 0
    col: int = 0


@dataclass(frozen=True, slots=True)
class PacmanGameOverEvent(WorldEvent):
    """Emitted when all dots are eaten or all lives are lost."""

    won: bool = False
    score: int = 0


# ------------------------------------------------------------------ #
#  Pac-Man Simulation World
# ------------------------------------------------------------------ #


class PacmanWorld(TileWorld):
    """Headless Pac-Man simulation world driven by declarative ``.world`` levels."""

    STEP_INTERVAL: float = 0.20

    def __init__(self) -> None:
        super().__init__(team_count=1, selection_enabled=False)
        self.core = PacmanCore()
        self._step_accum: float = 0.0
        self._explosion_seq: int = 0
        self.pacman_obj: TileGameObject | None = None
        self.ghost_objs: list[TileGameObject] = []

    def spawn(self, objects_spec: list[dict[str, Any]] | None = None) -> None:
        """Spawn entities from manifest ``objects`` and bind ``PacmanCore`` to map grids."""
        self.pacman_obj = None
        self.ghost_objs.clear()
        super().spawn(objects_spec)

        if not self.maps:
            return

        self._step_accum = 0.0
        keep_progress = bool(self.metadata.get('keep_progress', False))
        self._bind_level_from_map(keep_progress=keep_progress)
        self._sync_board_and_actors()

        self.emit_event(
            PacmanStateChangedEvent(
                score=self.core.score,
                lives=self.core.lives,
                fright_ticks=0,
                step_event='reset',
            )
        )

    def _bind_level_from_map(self, *, keep_progress: bool = False) -> None:
        """Read walls, dots, energizers, and actor spawns from active ``TileMap`` and entities."""
        board_arr = self.map.get_layer('board')
        wall_r, wall_c = np.nonzero(board_arr == TILE_WALL)
        walls = {(int(r), int(c)) for r, c in zip(wall_r, wall_c)}

        icons_arr = self.map.get_layer('icons')
        dot_r, dot_c = np.nonzero(icons_arr == ICON_DOT)
        dots = {(int(r), int(c)) for r, c in zip(dot_r, dot_c)}

        en_r, en_c = np.nonzero(icons_arr == ICON_ENERGIZER)
        energizers = {(int(r), int(c)) for r, c in zip(en_r, en_c)}

        ghost_entities: list[TileGameObject] = []
        for ent in self.entities:
            if not isinstance(ent, TileGameObject):
                continue
            ent.show_route = False
            if ent.kind == 'pacman' or ent.entity_id == 'pacman':
                self.pacman_obj = ent
            elif ent.kind == 'ghost' or ent.entity_id.startswith('ghost'):
                ghost_entities.append(ent)

        ghost_entities.sort(key=lambda e: e.entity_id)
        self.ghost_objs = ghost_entities

        player_spawn = (
            (int(round(self.pacman_obj.row)), int(round(self.pacman_obj.col)))
            if self.pacman_obj is not None
            else (11, 7)
        )
        ghost_spawns = [
            (
                int(round(g.row)),
                int(round(g.col)),
                tuple(getattr(g, 'tint_color', (0.95, 0.25, 0.25, 1.0))),  # type: ignore[arg-type]
            )
            for g in self.ghost_objs
        ]

        self.core.load_level(
            rows=self.map.rows,
            cols=self.map.cols,
            walls=walls,
            dots=dots,
            energizers=energizers,
            player_spawn=player_spawn,
            ghost_spawns=ghost_spawns,
            keep_progress=keep_progress,
        )

    def _restore_initial_icons_from_metadata(self) -> None:
        """Restore initial dots and energizers onto ``icons`` layer on level restart."""
        self.map.clear_layer('icons')
        layers_cfg = self.metadata.get('layers', {})
        icons_cfg = layers_cfg.get('icons', {}) if isinstance(layers_cfg, dict) else {}
        grid = icons_cfg.get('grid') if 'grid' in icons_cfg else icons_cfg.get('data')
        if isinstance(grid, list):
            for r, row_vals in enumerate(grid):
                if r >= self.map.rows or not isinstance(row_vals, (list, tuple)):
                    continue
                for c, val in enumerate(row_vals):
                    if c < self.map.cols and val:
                        self.map.set_tile('icons', r, c, int(val))

    def handle_command(self, command: WorldCommand) -> None:
        """Process queued direction or restart commands."""
        if isinstance(command, SetDirectionCommand):
            self.core.set_direction(command.direction)
        elif isinstance(command, RestartPacmanCommand):
            self.metadata['keep_progress'] = False
            self.clear(maps=False, clear_layers=('icons',))
            self._restore_initial_icons_from_metadata()
            self.spawn(self.metadata.get('objects'))

    def update_world(self, dt: float) -> None:
        """Advance entity effects and step grid-based Pac-Man/ghost simulation."""
        super().update_world(dt)

        if not self.maps or self.core.game_over or self.core.won:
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
    #  Internal Board & Actor Synchronization
    # ------------------------------------------------------------------ #

    def _spawn_boom(self, row: int, col: int) -> None:
        """Spawn an explosion effect entity at ``(row, col)``."""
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
        self.add_entity(boom)

    def _sync_board_and_actors(self) -> None:
        """Project dots/energizers onto ``icons`` layer and update actor transforms."""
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
