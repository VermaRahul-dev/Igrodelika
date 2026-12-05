from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from game_engine.protocols import WorldEvent
from game_engine.world import WorldCommand
from game_engine.worlds.tile.tile_object import TileGameObject
from game_engine.worlds.tile.tile_world import TileWorld
from model.snake_core import SnakeCore

TILE_BOARD_EVEN = 0
TILE_BOARD_ODD = 1

ICON_EMPTY = 0
ICON_BODY = 2
ICON_FOOD = 3


# ------------------------------------------------------------------ #
#  Команды (ViewModel -> World)
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class SetSnakeDirectionCommand(WorldCommand):
    direction: str = ''


@dataclass(frozen=True, slots=True)
class RestartSnakeCommand(WorldCommand):
    pass


# ------------------------------------------------------------------ #
#  События (World -> ViewModel)
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class SnakeStateChangedEvent(WorldEvent):
    score: int = 0
    length: int = 3
    step_event: str = ''


@dataclass(frozen=True, slots=True)
class SnakeExplosionEvent(WorldEvent):
    row: int = 0
    col: int = 0


@dataclass(frozen=True, slots=True)
class SnakeGameOverEvent(WorldEvent):
    won: bool = False
    score: int = 0


# ------------------------------------------------------------------ #
#  Игровой мир Змейки
# ------------------------------------------------------------------ #


class SnakeWorld(TileWorld):
    """Автономный игровой мир Змейки поверх TileWorld."""

    STEP_INTERVAL: float = 0.18

    def __init__(
        self,
        rows: int = 14,
        cols: int = 14,
        *,
        tileset_spec: dict[str, Any] | None = None,
    ) -> None:
        self.core = SnakeCore(rows=rows, cols=cols)
        self._init_tileset = tileset_spec
        self._step_accum: float = 0.0
        self._explosion_seq: int = 0
        self._head_tint: tuple[float, float, float, float] = (0.35, 0.95, 0.45, 1.0)
        self.head_obj: TileGameObject | None = None

        super().__init__(
            team_count=1,
            selection_enabled=False,
            auto_initialize=True,
        )

    def first_build_map(self) -> None:
        tmap = self.build_map(
            'snake_board',
            rows=self.core.rows,
            cols=self.core.cols,
            fog_enabled=False,
            hazards_enabled=False,
            default_move_cost=None,
            set_active=True,
        )
        tmap.add_visual_layer('board', z_index=0, default=TILE_BOARD_EVEN)
        tmap.add_visual_layer('icons', z_index=1, default=ICON_EMPTY)

        if self._init_tileset is not None:
            self.apply_tileset_spec(self._init_tileset)

        self._paint_checkerboard()

    def on_reset(self) -> None:
        self._step_accum = 0.0

    def first_spawn(self) -> None:
        self._step_accum = 0.0
        self.core.reset()

        hr, hc = self.core.snake[0]
        self.head_obj = TileGameObject(
            entity_id='snake_head',
            kind='snake_head',
            row=float(hr),
            col=float(hc),
            scale=0.88,
            show_route=False,
            tint_color=self._head_tint,
            assets={'default': 'mdi:pac-man'},
        )
        self.spawn(self.head_obj)

        self._sync_board()
        self.emit_event(
            SnakeStateChangedEvent(
                score=self.core.score,
                length=len(self.core.snake),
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

        # Подстраиваем контраст головы под яркость фона выбранной темы
        bg = ts_cfg.get('background_color', (0.07, 0.09, 0.08, 1.0))
        is_light = (sum(bg[:3]) / 3.0) > 0.5
        self._head_tint = (0.06, 0.42, 0.14, 1.0) if is_light else (0.35, 0.95, 0.45, 1.0)
        if self.head_obj is not None:
            self.head_obj.tint_color = self._head_tint

    def _paint_checkerboard(self) -> None:
        even_cells = []
        odd_cells = []
        for r in range(self.core.rows):
            for c in range(self.core.cols):
                if (r + c) % 2 == 0:
                    even_cells.append((r, c))
                else:
                    odd_cells.append((r, c))
        self.map.set_cells('board', even_cells, TILE_BOARD_EVEN)
        self.map.set_cells('board', odd_cells, TILE_BOARD_ODD)

    def handle_command(self, command: WorldCommand) -> None:
        if isinstance(command, SetSnakeDirectionCommand):
            self.core.set_direction(command.direction)
        elif isinstance(command, RestartSnakeCommand):
            self.reset_world()

    def update(self, dt: float) -> None:
        super().update(dt)

        if self.core.game_over or self.core.won:
            return

        self._step_accum += dt
        if self._step_accum < self.STEP_INTERVAL:
            return
        self._step_accum %= self.STEP_INTERVAL

        head_before = self.core.snake[0]
        step_ev = self.core.step()
        if step_ev == 'idle':
            return

        if step_ev == 'dead':
            self._spawn_boom(*head_before)
            self.emit_event(SnakeExplosionEvent(row=head_before[0], col=head_before[1]))
        else:
            self._sync_board()

        self.emit_event(
            SnakeStateChangedEvent(
                score=self.core.score,
                length=len(self.core.snake),
                step_event=step_ev,
            )
        )

        if step_ev in ('win', 'dead'):
            self.emit_event(
                SnakeGameOverEvent(
                    won=(step_ev == 'win'),
                    score=self.core.score,
                )
            )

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

    def _sync_board(self) -> None:
        self.map.clear_layer('icons')

        if self.core.food is not None:
            self.map.set_tile('icons', self.core.food[0], self.core.food[1], ICON_FOOD)

        if self.core.snake:
            hr, hc = self.core.snake[0]
            body = list(self.core.snake)[1:]
            if body:
                self.map.set_cells('icons', body, ICON_BODY)

            if self.head_obj is not None:
                self.head_obj.teleport(hr, hc)
                d = self.core.direction
                if d == 'left':
                    self.head_obj.flip_x, self.head_obj.angle = True, 0.0
                elif d == 'right':
                    self.head_obj.flip_x, self.head_obj.angle = False, 0.0
                elif d == 'up':
                    self.head_obj.flip_x, self.head_obj.angle = False, 90.0
                elif d == 'down':
                    self.head_obj.flip_x, self.head_obj.angle = False, -90.0
