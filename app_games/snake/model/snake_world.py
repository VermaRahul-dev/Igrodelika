from __future__ import annotations

from dataclasses import dataclass

from game_engine.protocols import WorldEvent
from game_engine.world import WorldCommand
from game_engine.worlds.tile.tile_object import TileGameObject
from game_engine.worlds.tile.tile_world import TileWorld
from app_games.snake.model.snake_core import SnakeCore

TILE_BOARD_EVEN = 0
TILE_BOARD_ODD = 1

ICON_EMPTY = 0
ICON_BODY = 2
ICON_FOOD = 3


# ------------------------------------------------------------------ #
#  Commands (ViewModel -> World)
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class SetSnakeDirectionCommand(WorldCommand):
    """Queue a direction change for the snake head."""

    direction: str = ''


@dataclass(frozen=True, slots=True)
class RestartSnakeCommand(WorldCommand):
    """Reset the current Snake session without rebuilding the board map."""


# ------------------------------------------------------------------ #
#  Events (World -> ViewModel)
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class SnakeStateChangedEvent(WorldEvent):
    """Emitted whenever score, length, or step outcome changes."""

    score: int = 0
    length: int = 3
    step_event: str = ''


@dataclass(frozen=True, slots=True)
class SnakeExplosionEvent(WorldEvent):
    """Emitted when the snake crashes at ``(row, col)``."""

    row: int = 0
    col: int = 0


@dataclass(frozen=True, slots=True)
class SnakeGameOverEvent(WorldEvent):
    """Emitted when the player fills the board or collides."""

    won: bool = False
    score: int = 0


# ------------------------------------------------------------------ #
#  Snake Simulation World
# ------------------------------------------------------------------ #


class SnakeWorld(TileWorld):
    """Headless Snake simulation world built on top of ``TileWorld``."""

    STEP_INTERVAL: float = 0.18

    def __init__(self) -> None:
        super().__init__(team_count=1, selection_enabled=False)
        self.core = SnakeCore(rows=14, cols=14)
        self._step_accum: float = 0.0
        self._explosion_seq: int = 0
        self.head_obj: TileGameObject | None = None

    @property
    def _head_tint(self) -> tuple[float, float, float, float]:
        """Compute high-contrast snake head tint from active tileset background luminance."""
        if not self.maps or not self.map.active_tileset:
            return (0.35, 0.95, 0.45, 1.0)
        ts_spec = self.map.tilesets.get(self.map.active_tileset, {})
        bg = (
            ts_spec.get('background_color', (0.07, 0.09, 0.08, 1.0))
            if isinstance(ts_spec, dict)
            else (0.07, 0.09, 0.08, 1.0)
        )
        is_light = (sum(bg[:3]) / 3.0) > 0.5
        return (0.06, 0.42, 0.14, 1.0) if is_light else (0.35, 0.95, 0.45, 1.0)

    def refresh_theme(self) -> None:
        """Update snake head tint after active tileset changes."""
        if self.head_obj is not None:
            self.head_obj.tint_color = self._head_tint

    def spawn_default(self) -> None:
        """Initialize checkerboard tiles, snake head entity, and food state."""
        if not self.maps:
            return

        self._step_accum = 0.0
        if self.core.rows != self.map.rows or self.core.cols != self.map.cols:
            self.core = SnakeCore(rows=self.map.rows, cols=self.map.cols)
        else:
            self.core.reset()

        self._paint_checkerboard()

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
        self.add_entity(self.head_obj)

        self._sync_board()
        self.emit_event(
            SnakeStateChangedEvent(
                score=self.core.score,
                length=len(self.core.snake),
                step_event='reset',
            )
        )

    def _paint_checkerboard(self) -> None:
        """Fill the ``board`` layer with alternating even/odd tiles."""
        even_cells: list[tuple[int, int]] = []
        odd_cells: list[tuple[int, int]] = []
        for r in range(self.map.rows):
            for c in range(self.map.cols):
                if (r + c) % 2 == 0:
                    even_cells.append((r, c))
                else:
                    odd_cells.append((r, c))
        self.map.set_cells('board', even_cells, TILE_BOARD_EVEN)
        self.map.set_cells('board', odd_cells, TILE_BOARD_ODD)

    def handle_command(self, command: WorldCommand) -> None:
        """Process queued direction or restart commands."""
        if isinstance(command, SetSnakeDirectionCommand):
            self.core.set_direction(command.direction)
        elif isinstance(command, RestartSnakeCommand):
            self.clear(maps=False, clear_layers=('icons',))
            self.spawn()

    def update_world(self, dt: float) -> None:
        """Advance entity effects and step grid-based snake movement on fixed intervals."""
        super().update_world(dt)

        if not self.maps or self.core.game_over or self.core.won:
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

    def _sync_board(self) -> None:
        """Project food, snake body segments, and head orientation onto the map."""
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
