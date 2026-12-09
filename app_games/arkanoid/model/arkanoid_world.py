from __future__ import annotations

from dataclasses import dataclass

from game_engine.protocols import WorldEvent
from game_engine.world import WorldCommand
from game_engine.worlds.tile.tile_object import TileGameObject
from game_engine.worlds.tile.tile_world import TileWorld
from app_games.arkanoid.model.arkanoid_core import ArkanoidCore


@dataclass(frozen=True, slots=True)
class MovePaddleCommand(WorldCommand):
    """Move the player paddle horizontally to ``target_col``."""

    target_col: float = 6.0


@dataclass(frozen=True, slots=True)
class LaunchBallCommand(WorldCommand):
    """Release sticky/held balls or fire paddle lasers."""


@dataclass(frozen=True, slots=True)
class RestartArkanoidCommand(WorldCommand):
    """Reset the current Arkanoid match without rebuilding the map."""


@dataclass(frozen=True, slots=True)
class ArkanoidStateChangedEvent(WorldEvent):
    """Emitted whenever score, lives, launch state, or bonus timers change."""

    score: int = 0
    lives: int = 3
    launched: bool = False
    active_timers: tuple[tuple[str, int], ...] = ()
    step_event: str = ''


@dataclass(frozen=True, slots=True)
class ArkanoidGameOverEvent(WorldEvent):
    """Emitted when all bricks are cleared or all lives are lost."""

    won: bool = False
    score: int = 0


class ArkanoidWorld(TileWorld):
    """Headless Arkanoid simulation world built on top of ``TileWorld``."""

    PADDLE_SPEED: float = 14.0

    def __init__(self) -> None:
        super().__init__(team_count=1, selection_enabled=False)
        self.core = ArkanoidCore(rows=18, cols=12)
        self._move_dir: float = 0.0
        self._initial_bricks: dict[tuple[int, int], int] = {}

        self.paddle_obj: TileGameObject | None = None
        self.ball_objs: dict[int, TileGameObject] = {}
        self.drop_objs: dict[int, TileGameObject] = {}
        self.laser_objs: dict[int, TileGameObject] = {}

    @property
    def _is_light_theme(self) -> bool:
        if not self.maps or not self.map.active_tileset:
            return False
        ts_spec = self.map.tilesets.get(self.map.active_tileset, {})
        bg = (
            ts_spec.get('background_color', (0.03, 0.04, 0.06, 1.0))
            if isinstance(ts_spec, dict)
            else (0.03, 0.04, 0.06, 1.0)
        )
        return (sum(bg[:3]) / 3.0) > 0.5

    def spawn_default(self) -> None:
        """Reset core game state and populate paddle, bricks, and ball entities from prefabs."""
        if not self.maps:
            return

        self._move_dir = 0.0
        self.paddle_obj = None
        self.ball_objs.clear()
        self.drop_objs.clear()
        self.laser_objs.clear()

        if not self._initial_bricks:
            for r in range(self.map.rows):
                for c in range(self.map.cols):
                    hp = int(self.map.get_tile('board', r, c))
                    if hp > 0:
                        self._initial_bricks[(r, c)] = hp

        if self.core.rows != self.map.rows or self.core.cols != self.map.cols:
            self.core = ArkanoidCore(rows=self.map.rows, cols=self.map.cols)
        else:
            self.core.reset()

        if self._initial_bricks:
            self.core.bricks = dict(self._initial_bricks)

        self.paddle_obj = self.spawn_entity(
            'paddle',
            entity_id='paddle',
            row=self.core.paddle_row - 0.5,
            col=self.core.paddle_col - self.core.paddle_half_w,
        )
        self._update_actor_tints()
        self._sync_bricks()
        self._sync_all_entities()
        self.emit_event(
            ArkanoidStateChangedEvent(
                score=self.core.score,
                lives=self.core.lives,
                launched=False,
                active_timers=(),
                step_event='reset',
            )
        )
        print("PADDLE:", self.paddle_obj.row, self.paddle_obj.col, self.paddle_obj.current_visual, self.paddle_obj.occupied_cells)
        print("BALL:", list(self.ball_objs.values())[0].row, list(self.ball_objs.values())[0].current_visual)


    def set_move_direction(self, move_dir: float) -> None:
        self._move_dir = move_dir

    def handle_command(self, command: WorldCommand) -> None:
        if isinstance(command, MovePaddleCommand):
            self.core.move_paddle_to(command.target_col)
            self._sync_all_entities()
        elif isinstance(command, LaunchBallCommand):
            action = self.core.launch_or_fire()
            if action:
                self._sync_all_entities()
                self.emit_event(
                    ArkanoidStateChangedEvent(
                        score=self.core.score,
                        lives=self.core.lives,
                        launched=self.core.has_launched_balls,
                        active_timers=self._timers_snapshot(),
                        step_event=action,
                    )
                )
        elif isinstance(command, RestartArkanoidCommand):
            self.clear(maps=False, clear_layers=('board',))
            self.spawn()

    def update_world(self, dt: float) -> None:
        super().update_world(dt)

        if not self.maps or self.core.game_over or self.core.won:
            return

        if self._move_dir != 0.0:
            self.core.move_paddle_to(
                self.core.paddle_col + self._move_dir * self.PADDLE_SPEED * dt
            )

        prev_timers = self._timers_snapshot()
        events = self.core.step(dt)
        need_brick_sync = False

        for ev, r, c in events:
            if ev in ('brick_hit', 'brick_break'):
                need_brick_sync = True
                if ev == 'brick_break':
                    self.spawn_entity('explosion', row=float(r), col=float(c), scale=1.2)
            elif ev == 'miss':
                self.spawn_entity('explosion', row=float(r), col=float(c), scale=2.0)
                self.emit_event(
                    ArkanoidStateChangedEvent(
                        score=self.core.score,
                        lives=self.core.lives,
                        launched=False,
                        active_timers=(),
                        step_event='miss',
                    )
                )
            elif ev in ('over', 'win'):
                self.emit_event(
                    ArkanoidGameOverEvent(
                        won=(ev == 'win'),
                        score=self.core.score,
                    )
                )

        cur_timers = self._timers_snapshot()
        if need_brick_sync or cur_timers != prev_timers:
            if need_brick_sync:
                self._sync_bricks()
            self.emit_event(
                ArkanoidStateChangedEvent(
                    score=self.core.score,
                    lives=self.core.lives,
                    launched=self.core.has_launched_balls,
                    active_timers=cur_timers,
                    step_event='score',
                )
            )

        self._sync_all_entities()

    def _timers_snapshot(self) -> tuple[tuple[str, int], ...]:
        return tuple(
            (kind, max(1, int(round(sec))))
            for kind, sec in self.core.active_timers.items()
        )

    def _update_actor_tints(self) -> None:
        is_light = self._is_light_theme
        ball_color = (0.12, 0.16, 0.22, 1.0) if is_light else (1.00, 1.00, 1.00, 1.0)
        for b_obj in self.ball_objs.values():
            b_obj.tint_color = ball_color

        if self.paddle_obj is not None:
            if 'laser' in self.core.active_timers:
                self.paddle_obj.tint_color = (0.95, 0.28, 0.32, 1.0)
            elif 'sticky' in self.core.active_timers:
                self.paddle_obj.tint_color = (0.95, 0.72, 0.10, 1.0)
            else:
                self.paddle_obj.tint_color = (
                    (0.00, 0.55, 0.50, 1.0) if is_light else (0.25, 0.90, 0.85, 1.0)
                )

    def _sync_bricks(self) -> None:
        self.map.clear_layer('board')
        for (r, c), hp in self.core.bricks.items():
            self.map.set_tile('board', r, c, hp)

    def _sync_all_entities(self) -> None:
        if self.paddle_obj is not None:
            self.paddle_obj.scale_x = self.core.paddle_half_w / self.core.BASE_PADDLE_HALF_W
            self.paddle_obj.row = self.core.paddle_row - 0.5
            self.paddle_obj.col = self.core.paddle_col - 1.5
            self._update_actor_tints()

        active_ball_ids = {b.uid for b in self.core.balls}
        for uid in list(self.ball_objs.keys()):
            if uid not in active_ball_ids:
                self.remove_entity(f'ball_{uid}')
                del self.ball_objs[uid]

        ball_color = (0.12, 0.16, 0.22, 1.0) if self._is_light_theme else (1.00, 1.00, 1.00, 1.0)
        for ball in self.core.balls:
            b_obj = self.ball_objs.get(ball.uid)
            if b_obj is None:
                b_obj = self.spawn_entity(
                    'ball',
                    entity_id=f'ball_{ball.uid}',
                    tint_color=ball_color,
                )
                self.ball_objs[ball.uid] = b_obj
            b_obj.row = ball.r - 0.5
            b_obj.col = ball.c - 0.5

        active_drop_ids = {d.uid for d in self.core.drops}
        for uid in list(self.drop_objs.keys()):
            if uid not in active_drop_ids:
                self.remove_entity(f'drop_{uid}')
                del self.drop_objs[uid]

        for drop in self.core.drops:
            d_obj = self.drop_objs.get(drop.uid)
            if d_obj is None:
                d_obj = self.spawn_entity(
                    f'bonus_{drop.kind}',
                    entity_id=f'drop_{drop.uid}',
                )
                self.drop_objs[drop.uid] = d_obj
            d_obj.row = drop.r - 0.5
            d_obj.col = drop.c - 0.5

        active_laser_ids = {l.uid for l in self.core.lasers}
        for uid in list(self.laser_objs.keys()):
            if uid not in active_laser_ids:
                self.remove_entity(f'laser_{uid}')
                del self.laser_objs[uid]

        for bolt in self.core.lasers:
            l_obj = self.laser_objs.get(bolt.uid)
            if l_obj is None:
                l_obj = self.spawn_entity(
                    'laser',
                    entity_id=f'laser_{bolt.uid}',
                )
                self.laser_objs[bolt.uid] = l_obj
            l_obj.row = bolt.r - 0.5
            l_obj.col = bolt.c - 0.5
