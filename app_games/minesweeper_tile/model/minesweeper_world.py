from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from game_engine.protocols import WorldEvent
from game_engine.world import WorldCommand
from game_engine.worlds.tile.tile_object import TileGameObject
from game_engine.worlds.tile.tile_world import TileWorld
from model.minesweeper_core import MinesweeperCore


@dataclass(frozen=True)
class RevealCellCommand(WorldCommand):
    row: int = 0
    col: int = 0


@dataclass(frozen=True)
class ToggleFlagCommand(WorldCommand):
    row: int = 0
    col: int = 0


@dataclass(frozen=True)
class BoardCellsChangedEvent(WorldEvent):
    cells: tuple[tuple[int, int], ...]
    remaining_mines: int
    first_move: bool


@dataclass(frozen=True)
class MinesweeperGameOverEvent(WorldEvent):
    won: bool
    boom_cell: tuple[int, int] | None = None


class MinesweeperWorld(TileWorld):
    """Автономный мир Сапёра, связывающий MinesweeperCore с TileMap и событиями."""

    TOKEN_TO_ICON_ID = {
        'closed': 0,
        'empty': 0,
        **{f'number_{i}': i for i in range(1, 9)},
        'flag': 9,
        'wrong_flag': 10,
        'mine': 11,
        'mine_exploded': 12,
    }

    def __init__(
        self,
        rows: int,
        cols: int,
        mines: int,
        *,
        tileset_spec: dict[str, Any] | None = None,
    ) -> None:
        self._init_rows = int(rows)
        self._init_cols = int(cols)
        self._init_mines = int(mines)
        self._init_tileset = tileset_spec
        self.core: MinesweeperCore = MinesweeperCore(
            self._init_rows, self._init_cols, self._init_mines
        )

        super().__init__(
            team_count=1,
            selection_enabled=False,
            auto_initialize=True,
        )

    def first_build_map(self) -> None:
        tmap = self.build_map(
            'board_map',
            rows=self._init_rows,
            cols=self._init_cols,
            fog_enabled=False,
            hazards_enabled=False,
            default_move_cost=None,
            set_active=True,
        )
        tmap.add_visual_layer('board', z_index=0, default=0)
        tmap.add_visual_layer('icons', z_index=1, default=0)
        if self._init_tileset is not None:
            self.apply_tileset_spec(self._init_tileset)

    def first_spawn(self) -> None:
        self.core = MinesweeperCore(
            self._init_rows, self._init_cols, self._init_mines
        )

    def apply_tileset_spec(self, spec: dict[str, Any]) -> None:
        """Применить загруженный из YAML словарь темы к слоям карты."""
        self._init_tileset = spec
        ts_cfg = spec.get('tileset', spec)
        for layer_name, raw_tiles in ts_cfg.get('layers', {}).items():
            if layer_name in self.map.visual_layers and isinstance(raw_tiles, dict):
                tiles = {int(tid): val for tid, val in raw_tiles.items()}
                self.map.set_layer_tileset(layer_name, tiles)

    def handle_command(self, command: WorldCommand) -> None:
        if isinstance(command, RevealCellCommand):
            self._do_reveal(command.row, command.col)
        elif isinstance(command, ToggleFlagCommand):
            self._do_flag(command.row, command.col)

    def _do_reveal(self, row: int, col: int) -> None:
        if self.core.game_over:
            return
        was_first = self.core.first_click
        status, changed = self.core.reveal(row, col)
        if status == 'ignored':
            return

        self._project_to_tilemap(changed)
        self.emit(BoardCellsChangedEvent(
            cells=tuple(changed),
            remaining_mines=self.core.remaining_mines,
            first_move=was_first,
        ))

        if status == 'boom':
            boom = TileGameObject(
                entity_id=f'boom_{row}_{col}',
                kind='explosion',
                is_effect=True,
                row=float(row),
                col=float(col),
                scale=2.6,
                assets={'boom': 'explosion'},
                initial_state='boom',
            )
            self.spawn(boom)
            self.emit(MinesweeperGameOverEvent(won=False, boom_cell=(row, col)))
        elif status == 'win':
            self.emit(MinesweeperGameOverEvent(won=True))

    def _do_flag(self, row: int, col: int) -> None:
        if self.core.game_over:
            return
        changed = self.core.toggle_flag(row, col)
        if changed:
            self._project_to_tilemap(changed)
            self.emit(BoardCellsChangedEvent(
                cells=tuple(changed),
                remaining_mines=self.core.remaining_mines,
                first_move=False,
            ))

    def _project_to_tilemap(self, cells: list[tuple[int, int]]) -> None:
        for r, c in cells:
            token = self.core.get_cell_token(r, c)
            bg_id = 2 if token == 'mine_exploded' else (0 if token in ('closed', 'flag') else 1)
            icon_id = self.TOKEN_TO_ICON_ID.get(token, 0)
            self.map.set_tile('board', r, c, bg_id)
            self.map.set_tile('icons', r, c, icon_id)

    def reset_board(self, mines: int) -> None:
        """Быстрый сброс доски того же размера без пересоздания TileMap и потери тем UI."""
        self._init_mines = int(mines)
        for ent in list(self.entities):
            self.despawn(ent.entity_id)
        self.map.clear_layer('board')
        self.map.clear_layer('icons')
        self.first_spawn()

    def resize_board(self, rows: int, cols: int, mines: int) -> None:
        """Пересоздать карту с новым размером, сохранив слои и текущую тему UI."""
        self._init_rows = int(rows)
        self._init_cols = int(cols)
        self._init_mines = int(mines)
        self.resize_map(rows, cols, respawn=True)
