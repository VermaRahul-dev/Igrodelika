from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from game_kit.world.protocols import WorldEvent
from game_kit.world import WorldCommand
from game_kit.worlds.tile.tile_world import TileWorld
from app_games.tetris.model.tetris_core import ShapeMap, TetrisCore

TILE_EMPTY = 0
TILE_GHOST = 8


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


class TetrisWorld(TileWorld):
    """Мир Тетриса, управляемый декларативным манифестом tetris.world (слои board и locked)."""

    def __init__(
        self,
        manifest: dict[str, Any],
        tileset_name: str = 'tetris_dark',
    ) -> None:
        super().__init__(team_count=1, selection_enabled=False)
        self._tileset_name: str = tileset_name
        self._drop_accum: float = 0.0

        self.core = TetrisCore(rows=20, cols=10)
        self.build(manifest, default_tileset=tileset_name)

    def spawn(self, objects_spec: list[dict[str, Any]] | None = None) -> None:
        super().spawn(objects_spec)
        if self.map is not None:
            self.core.rows = self.map.rows
            self.core.cols = self.map.cols

        shapes = self._extract_shapes_from_manifest()
        if shapes:
            self.core.configure_shapes(shapes)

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

    def set_tileset(self, tileset_name: str) -> None:
        self._tileset_name = tileset_name
        if self.map is not None:
            self.map.set_tileset(tileset_name)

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
            self.clear(maps=False, clear_layers=('board', 'locked'))
            self.spawn()

    def update_world(self, dt: float) -> None:
        super().update_world(dt)

        if not self.maps or self.core.game_over:
            return

        if self.core.is_grounded:
            self._drop_accum = 0.0
            locked_res = self.core.tick_lock(dt)
            if locked_res is not None:
                ev, cleared = locked_res
                self._handle_step_outcome(ev, cleared)
            return

        self._drop_accum += dt
        interval = self.core.drop_interval
        if self._drop_accum < interval:
            return
        self._drop_accum %= interval

        ev, cleared = self.core.step_down(soft_drop=False)
        self._handle_step_outcome(ev, cleared)

    def _extract_shapes_from_manifest(self) -> ShapeMap:
        shapes: ShapeMap = {}
        for type_name, spec in self.object_types.items():
            if spec.get('entity_type') != 'piece':
                continue
            props = spec.get('props', {})
            tile_id = int(props.get('tile_id', 1))
            raw_rots = props.get('rotations', [])
            if not isinstance(raw_rots, (list, tuple)) or not raw_rots:
                continue

            parsed_rots: list[tuple[tuple[int, int], ...]] = []
            for rot in raw_rots:
                if not isinstance(rot, (list, tuple)) or not rot:
                    continue
                if isinstance(rot[0], (list, tuple)):
                    pts = tuple((int(pt[0]), int(pt[1])) for pt in rot)
                else:
                    nums = [int(v) for v in rot]
                    pts = tuple((nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2))
                if pts:
                    parsed_rots.append(pts)

            if parsed_rots:
                shapes[type_name] = (tile_id, tuple(parsed_rots))
        return shapes

    def _handle_step_outcome(self, ev: str, cleared_rows: list[int]) -> None:
        if cleared_rows:
            for r in cleared_rows:
                for c in range(self.core.cols):
                    self.spawn_entity('line_fx', row=float(r), col=float(c))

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

    def _sync_board(self) -> None:
        self.map.clear_layer('board', TILE_EMPTY)
        self.map.clear_layer('locked', TILE_EMPTY)

        # 1. Зафиксированные блоки — в отдельный верхний слой locked
        for (r, c), tile_id in self.core.locked.items():
            self.map.set_tile('locked', r, c, tile_id)

        if self.core.game_over:
            return

        # 2. Ghost-тень падения — в базовый слой board
        for r, c in self.core.get_ghost_cells():
            if 0 <= r < self.core.rows and 0 <= c < self.core.cols:
                self.map.set_tile('board', r, c, TILE_GHOST)

        # 3. Активная падающая фигура — в слой board
        active_id = self.core.current_tile_id
        for r, c in self.core.get_active_cells():
            if 0 <= r < self.core.rows and 0 <= c < self.core.cols:
                self.map.set_tile('board', r, c, active_id)
