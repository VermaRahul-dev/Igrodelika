from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from game_engine.protocols import WorldEvent
from game_engine.world import WorldCommand
from game_engine.worlds.tile.tile_object import TileGameObject
from game_engine.worlds.tile.tile_world import TileWorld
from model.sokoban_core import SokobanCore

TILE_FLOOR = 0
TILE_WALL = 1
TILE_TARGET_FLOOR = 2

ICON_EMPTY = 0
ICON_TARGET = 1
ICON_BOX = 2
ICON_BOX_ON_TARGET = 3

DIR_TO_ANGLE: dict[tuple[int, int], float] = {
    (0, 1): 0.0,
    (-1, 0): 90.0,
    (0, -1): 180.0,
    (1, 0): 270.0,
}


# ------------------------------------------------------------------ #
#  Команды (ViewModel -> World)
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class MovePlayerCommand(WorldCommand):
    dr: int = 0
    dc: int = 0


@dataclass(frozen=True, slots=True)
class UndoMoveCommand(WorldCommand):
    pass


@dataclass(frozen=True, slots=True)
class RestartLevelCommand(WorldCommand):
    pass


@dataclass(frozen=True, slots=True)
class SelectLevelCommand(WorldCommand):
    level_index: int = 0


# ------------------------------------------------------------------ #
#  События (World -> ViewModel)
# ------------------------------------------------------------------ #


@dataclass(frozen=True, slots=True)
class SokobanStateChangedEvent(WorldEvent):
    level_index: int = 0
    level_count: int = 1
    moves: int = 0
    pushes: int = 0
    can_undo: bool = False
    step_event: str = ''


@dataclass(frozen=True, slots=True)
class SokobanLevelWinEvent(WorldEvent):
    level_index: int = 0
    moves: int = 0
    pushes: int = 0
    has_next: bool = False


# ------------------------------------------------------------------ #
#  Игровой мир Сокобана (мультикарты по уровням)
# ------------------------------------------------------------------ #


class SokobanWorld(TileWorld):
    """Мир Сокобана, где каждый уровень хранится как отдельная TileMap в self.maps."""

    def __init__(self, tileset_spec: dict[str, Any] | None = None) -> None:
        self.core = SokobanCore()
        self._init_tileset = tileset_spec
        self._fx_seq: int = 0
        self.player_obj: TileGameObject | None = None

        super().__init__(
            team_count=1,
            selection_enabled=False,
            auto_initialize=True,
        )

    def first_build_map(self) -> None:
        # Создаём отдельную TileMap для каждого уровня заранее
        for idx, raw in enumerate(self.core.levels):
            rows = len(raw)
            cols = max(len(line) for line in raw)
            tmap = self.build_map(
                f'level_{idx}',
                rows=rows,
                cols=cols,
                fog_enabled=False,
                hazards_enabled=False,
                default_move_cost=None,
                set_active=(idx == 0),
            )
            tmap.add_visual_layer('board', z_index=0, default=TILE_FLOOR)
            tmap.add_visual_layer('icons', z_index=1, default=ICON_EMPTY)

        if self._init_tileset is not None:
            self.apply_tileset_spec(self._init_tileset)

    def first_spawn(self) -> None:
        self._activate_current_level_map()
        self._spawn_player()
        self._sync_level()
        self._emit_state('reset')

    def apply_tileset_spec(self, spec: dict[str, Any]) -> None:
        self._init_tileset = spec
        ts_cfg = spec.get('tileset', spec)
        for tmap in self.maps.values():
            for layer_name, raw_tiles in ts_cfg.get('layers', {}).items():
                if layer_name in tmap.visual_layers and isinstance(raw_tiles, dict):
                    tiles = {int(tid): val for tid, val in raw_tiles.items()}
                    tmap.set_layer_tileset(layer_name, tiles)

    def handle_command(self, command: WorldCommand) -> None:
        if isinstance(command, MovePlayerCommand):
            res = self.core.move(command.dr, command.dc)
            if res != 'blocked':
                self._sync_level()
                self._emit_state(res)
                if res == 'win':
                    self._spawn_win_fx()
                    self.emit_event(
                        SokobanLevelWinEvent(
                            level_index=self.core.level_index,
                            moves=self.core.moves,
                            pushes=self.core.pushes,
                            has_next=self.core.has_next_level,
                        )
                    )
        elif isinstance(command, UndoMoveCommand):
            if self.core.undo():
                self._sync_level()
                self._emit_state('undo')
        elif isinstance(command, RestartLevelCommand):
            self.core.reset_level()
            self.reset_world(clear_layers=('board', 'icons'))
        elif isinstance(command, SelectLevelCommand):
            self.core.load_level(command.level_index)
            self.reset_world(clear_layers=('board', 'icons'))

    # ------------------------------------------------------------------ #
    #  Внутренние методы работы с мультикартами и синхронизации
    # ------------------------------------------------------------------ #

    def _activate_current_level_map(self) -> None:
        map_id = f'level_{self.core.level_index}'
        if map_id in self.maps:
            self.set_active_map(map_id)

    def _spawn_player(self) -> None:
        r, c = self.core.player_pos
        self.player_obj = TileGameObject(
            entity_id='worker',
            kind='worker',
            row=float(r),
            col=float(c),
            scale=0.82,
            show_route=False,
            tint_color=(0.20, 0.78, 0.95, 1.0),
            assets={'default': 'mdi:account-hard-hat'},
        )
        self.spawn(self.player_obj)

    def _spawn_win_fx(self) -> None:
        for r, c in self.core.targets:
            self._fx_seq += 1
            boom = TileGameObject(
                entity_id=f'soko_fx_{self._fx_seq}',
                kind='explosion',
                is_effect=True,
                row=float(r),
                col=float(c),
                scale=1.3,
                assets={'boom': 'explosion'},
                initial_state='boom',
            )
            self.spawn(boom)

    def _sync_level(self) -> None:
        self.map.clear_layer('board')
        self.map.clear_layer('icons')

        for r in range(self.core.rows):
            for c in range(self.core.cols):
                pos = (r, c)
                if pos in self.core.walls:
                    self.map.set_tile('board', r, c, TILE_WALL)
                elif pos in self.core.targets:
                    self.map.set_tile('board', r, c, TILE_TARGET_FLOOR)
                    self.map.set_tile('icons', r, c, ICON_TARGET)

        for r, c in self.core.boxes:
            icon_id = ICON_BOX_ON_TARGET if (r, c) in self.core.targets else ICON_BOX
            self.map.set_tile('icons', r, c, icon_id)

        if self.player_obj is not None:
            pr, pc = self.core.player_pos
            self.player_obj.row = float(pr)
            self.player_obj.col = float(pc)
            self.player_obj.angle = DIR_TO_ANGLE.get(self.core.player_dir, 0.0)

    def _emit_state(self, step_event: str) -> None:
        self.emit_event(
            SokobanStateChangedEvent(
                level_index=self.core.level_index,
                level_count=self.core.level_count,
                moves=self.core.moves,
                pushes=self.core.pushes,
                can_undo=self.core.can_undo,
                step_event=step_event,
            )
        )
