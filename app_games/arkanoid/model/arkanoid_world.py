from __future__ import annotations

from dataclasses import dataclass

from game_engine.protocols import WorldEvent
from game_engine.world import WorldCommand
from game_engine.worlds.tile.tile_object import TileGameObject
from game_engine.worlds.tile.tile_world import TileWorld
from app_games.arkanoid.model.arkanoid_core import ArkanoidCore

TILE_EMPTY = 0

BONUS_VISUALS: dict[str, tuple[str, tuple[float, float, float, float]]] = {
    'wide':   ('mdi:arrow-expand-horizontal', (0.20, 0.85, 0.95, 1.0)),
    'sticky': ('mdi:magnet',                  (1.00, 0.82, 0.15, 1.0)),
    'laser':  ('mdi:flash',                   (1.00, 0.30, 0.35, 1.0)),
    'multi':  ('mdi:dots-triangle',           (0.30, 0.92, 0.45, 1.0)),
}


# ------------------------------------------------------------------ #
#  Commands (ViewModel -> World)
# ------------------------------------------------------------------ #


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


# ------------------------------------------------------------------ #
#  Events (World -> ViewModel)
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class ArkanoidStateChangedEvent(WorldEvent):
    """Emitted whenever score, lives, launch state, or bonus timers change."""

    score: int = 0
    lives: int = 3
    launched: bool = False
    active_timers: tuple[tuple[str, int], ...] = ()
    step_event: str = ''


@dataclass(frozen=True, slots=True)
class ArkanoidExplosionEvent(WorldEvent):
    """Emitted when a brick breaks or a ball is lost at ``(row, col)``."""

    row: int = 0
    col: int = 0


@dataclass(frozen=True, slots=True)
class ArkanoidGameOverEvent(WorldEvent):
    """Emitted when all bricks are cleared or all lives are lost."""

    won: bool = False
    score: int = 0


# ------------------------------------------------------------------ #
#  Arkanoid Simulation World
# ------------------------------------------------------------------ #


class ArkanoidWorld(TileWorld):
    """Headless Arkanoid simulation world built on top of ``TileWorld``."""

    PADDLE_SPEED: float = 14.0

    def __init__(self) -> None:
        super().__init__(team_count=1, selection_enabled=False)
        self.core = ArkanoidCore(rows=18, cols=12)
        self._move_dir: float = 0.0
        self._explosion_seq: int = 0

        self.paddle_obj: TileGameObject | None = None
        self.ball_objs: dict[int, TileGameObject] = {}
        self.drop_objs: dict[int, TileGameObject] = {}
        self.laser_objs: dict[int, TileGameObject] = {}

    @property
    def _is_light_theme(self) -> bool:
        """Return ``True`` if the active tileset background luminance exceeds 0.5."""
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
        """Reset core game state and populate paddle, bricks, and ball entities."""
        if not self.maps:
            return

        self._move_dir = 0.0
        self.paddle_obj = None
        self.ball_objs.clear()
        self.drop_objs.clear()
        self.laser_objs.clear()

        if self.core.rows != self.map.rows or self.core.cols != self.map.cols:
            self.core = ArkanoidCore(rows=self.map.rows, cols=self.map.cols)
        else:
            self.core.reset()

        self._spawn_paddle()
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
    def set_move_direction(self, move_dir: float) -> None:
        """Set continuous horizontal paddle movement direction (``-1.0`` .. ``1.0``)."""
        self._move_dir = move_dir

    def handle_command(self, command: WorldCommand) -> None:
        """Process queued player commands."""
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
        """Advance entity effects, paddle movement, ball physics, and emit state events."""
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
                    self._spawn_boom(r, c, scale=1.2)
                    self.emit_event(ArkanoidExplosionEvent(row=r, col=c))
            elif ev == 'miss':
                self._spawn_boom(r, c, scale=2.0)
                self.emit_event(ArkanoidExplosionEvent(row=r, col=c))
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

    # ------------------------------------------------------------------ #
    #  Internal Entity & Tile Synchronization
    # ------------------------------------------------------------------ #

    def _timers_snapshot(self) -> tuple[tuple[str, int], ...]:
        """Return rounded remaining seconds for all active power-up timers."""
        return tuple(
            (kind, max(1, int(round(sec))))
            for kind, sec in self.core.active_timers.items()
        )

    def _update_actor_tints(self) -> None:
        """Adjust ball and paddle tint colors based on active theme and power-ups."""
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

    def _spawn_paddle(self) -> None:
        """Create and register the player paddle entity."""
        self.paddle_obj = TileGameObject(
            entity_id='paddle',
            kind='paddle',
            footprint=(1, 3),
            bound_type='rect',
            row=self.core.paddle_row - 0.5,
            col=self.core.paddle_col - self.core.paddle_half_w,
            scale=1.0,
            show_route=False,
            assets={'default': {'color': (1.0, 1.0, 1.0, 1.0)}},
        )
        self.paddle_obj.scale_y = 0.4
        self.add_entity(self.paddle_obj)
        self._update_actor_tints()

    def _spawn_boom(self, row: int, col: int, scale: float = 1.2) -> None:
        """Spawn a transient explosion effect entity at ``(row, col)``."""
        self._explosion_seq += 1
        boom = TileGameObject(
            entity_id=f'boom_{self._explosion_seq}',
            kind='explosion',
            is_effect=True,
            row=float(row),
            col=float(col),
            scale=scale,
            assets={'boom': 'explosion'},
            initial_state='boom',
        )
        self.add_entity(boom)

    def _sync_bricks(self) -> None:
        """Project active brick hitpoints onto the ``board`` visual layer."""
        self.map.clear_layer('board')
        for (r, c), hp in self.core.bricks.items():
            self.map.set_tile('board', r, c, hp)

    def _sync_all_entities(self) -> None:
        """Synchronize paddle, balls, power-up drops, and laser bolts with core state."""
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
                b_obj = TileGameObject(
                    entity_id=f'ball_{ball.uid}',
                    kind='ball',
                    footprint=(1, 1),
                    bound_type='circle',
                    bound_value=self.core.ball_radius,
                    scale=self.core.ball_radius * 2.0,
                    show_route=False,
                    tint_color=ball_color,
                    assets={'default': 'mdi:circle'},
                )
                self.ball_objs[ball.uid] = b_obj
                self.add_entity(b_obj)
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
                icon_name, tint = BONUS_VISUALS.get(drop.kind, ('mdi:star', (1.0, 1.0, 1.0, 1.0)))
                d_obj = TileGameObject(
                    entity_id=f'drop_{drop.uid}',
                    kind='bonus',
                    footprint=(1, 1),
                    scale=0.78,
                    show_route=False,
                    tint_color=tint,
                    assets={'default': icon_name},
                )
                self.drop_objs[drop.uid] = d_obj
                self.add_entity(d_obj)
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
                l_obj = TileGameObject(
                    entity_id=f'laser_{bolt.uid}',
                    kind='laser',
                    footprint=(1, 1),
                    scale=1.0,
                    show_route=False,
                    tint_color=(1.0, 0.25, 0.30, 1.0),
                    assets={'default': {'color': (1.0, 1.0, 1.0, 1.0)}},
                )
                l_obj.scale_x = 0.14
                l_obj.scale_y = 0.55
                self.laser_objs[bolt.uid] = l_obj
                self.add_entity(l_obj)
            l_obj.row = bolt.r - 0.5
            l_obj.col = bolt.c - 0.5
