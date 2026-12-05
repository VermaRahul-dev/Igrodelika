from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from game_engine.protocols import WorldEvent
from game_engine.world import WorldCommand
from game_engine.worlds.tile.tile_object import TileGameObject
from game_engine.worlds.tile.tile_world import TileWorld
from model.tetris_core import TetrisCore

TILE_EMPTY = 0
TILE_GHOST = 8


# ------------------------------------------------------------------ #
#  Команды (ViewModel -> World)
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class MoveTetrisCommand(WorldCommand):
    dc: int = 0


@dataclass(frozen=True, slots=True)
class RotateTetrisCommand(WorldCommand):
    pass


@dataclass(frozen=True, slots=True)
class SoftDropCommand(WorldCommand):
    pass


@dataclass(frozen=True, slots=True)
class HardDropCommand(WorldCommand):
    pass


@dataclass(frozen=True, slots=True)
class RestartTetrisCommand(WorldCommand):
    pass


# ------------------------------------------------------------------ #
#  События (World -> ViewModel)
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class TetrisStateChangedEvent(WorldEvent):
    score: int = 0
    lines: int = 0
    level: int = 1
    cleared_count: int = 0
    step_event: str = ''


@dataclass(frozen=True, slots=True)
class TetrisGameOverEvent(WorldEvent):
    score: int = 0
    lines: int = 0


# ------------------------------------------------------------------ #
#  Игровой мир Тетриса
# ------------------------------------------------------------------ #


class TetrisWorld(TileWorld):
    """Автономный мир Тетриса поверх TileWorld."""

    def __init__(
        self,
        rows: int = 20,
        cols: int = 10,
        *,
        tileset_spec: dict[str, Any] | None = None,
    ) -> None:
        self.core = TetrisCore(rows=rows, cols=cols)
        self._init_tileset = tileset_spec
        self._drop_accum: float = 0.0
        self._fx_seq: int = 0

        super().__init__(
            team_count=1,
            selection_enabled=False,
            auto_initialize=True,
        )

    def first_build_map(self) -> None:
        tmap = self.build_map(
            'tetris_board',
            rows=self.core.rows,
            cols=self.core.cols,
            fog_enabled=False,
            hazards_enabled=False,
            default_move_cost=None,
            set_active=True,
        )
        tmap.add_visual_layer('board', z_index=0, default=TILE_EMPTY)
        if self._init_tileset is not None:
            self.apply_tileset_spec(self._init_tileset)

    def on_reset(self) -> None:
        self._drop_accum = 0.0

    def first_spawn(self) -> None:
        self._drop_accum = 0.0
        self.core.reset()
        self._sync_board()
        self.emit_event(
            TetrisStateChangedEvent(
                score=self.core.score,
                lines=self.core.lines,
                level=self.core.level,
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
        if isinstance(command, MoveTetrisCommand):
            if self.core.move_horizontal(command.dc):
                self._sync_board()
        elif isinstance(command, RotateTetrisCommand):
            if self.core.rotate_cw():
                self._sync_board()
        elif isinstance(command, SoftDropCommand):
            ev, cleared = self.core.step_down(soft_drop=True)
            self._handle_step_outcome(ev, cleared)
        elif isinstance(command, HardDropCommand):
            ev, cleared = self.core.hard_drop()
            self._handle_step_outcome(ev, cleared)
        elif isinstance(command, RestartTetrisCommand):
            self.reset_world(clear_layers=('board',))

    def update(self, dt: float) -> None:
        super().update(dt)

        if self.core.game_over:
            return

        self._drop_accum += dt
        interval = self.core.drop_interval
        if self._drop_accum < interval:
            return
        self._drop_accum %= interval

        ev, cleared = self.core.step_down(soft_drop=False)
        self._handle_step_outcome(ev, cleared)

    # ------------------------------------------------------------------ #
    #  Внутренние методы проекции на карту и эффектов
    # ------------------------------------------------------------------ #

    def _handle_step_outcome(self, ev: str, cleared_rows: list[int]) -> None:
        if cleared_rows:
            self._spawn_line_clear_fx(cleared_rows)

        self._sync_board()
        self.emit_event(
            TetrisStateChangedEvent(
                score=self.core.score,
                lines=self.core.lines,
                level=self.core.level,
                cleared_count=len(cleared_rows),
                step_event=ev,
            )
        )
        if ev == 'over':
            self.emit_event(TetrisGameOverEvent(score=self.core.score, lines=self.core.lines))

    def _spawn_line_clear_fx(self, cleared_rows: list[int]) -> None:
        for r in cleared_rows:
            for c in range(self.core.cols):
                self._fx_seq += 1
                boom = TileGameObject(
                    entity_id=f'line_fx_{self._fx_seq}',
                    kind='explosion',
                    is_effect=True,
                    row=float(r),
                    col=float(c),
                    scale=1.15,
                    assets={'boom': 'explosion'},
                    initial_state='boom',
                )
                self.spawn(boom)

    def _sync_board(self) -> None:
        self.map.clear_layer('board')

        # 1. Зафиксированные блоки
        for (r, c), tile_id in self.core.locked.items():
            self.map.set_tile('board', r, c, tile_id)

        if self.core.game_over:
            return

        # 2. Ghost-тень падения
        for r, c in self.core.get_ghost_cells():
            if 0 <= r < self.core.rows and 0 <= c < self.core.cols:
                self.map.set_tile('board', r, c, TILE_GHOST)

        # 3. Активная падающая фигура поверх тени
        active_id = self.core.current_tile_id
        for r, c in self.core.get_active_cells():
            if 0 <= r < self.core.rows and 0 <= c < self.core.cols:
                self.map.set_tile('board', r, c, active_id)
