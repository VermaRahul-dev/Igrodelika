from __future__ import annotations

from typing import Any

from game_engine.worlds.tile.tile_object import TileGameObject
from game_engine.worlds.tile.tile_world import TileWorld
from model.battleship_core import BattleshipCore

CELL_WATER = 0
CELL_SHIP = 1
CELL_HIT = 2
CELL_SUNK = 3
CELL_PREVIEW_OK = 4
CELL_PREVIEW_BAD = 5

ICON_NONE = 0
ICON_MISS = 1
ICON_FIRE = 2


class BattleshipBoardWorld(TileWorld):
    """Отдельное поле 10x10 (свой флот или радар противника) поверх TileWorld."""

    def __init__(
        self,
        core: BattleshipCore,
        *,
        is_enemy: bool,
        tileset_spec: dict[str, Any] | None = None,
    ) -> None:
        self.core = core
        self.is_enemy = is_enemy
        self._init_tileset = tileset_spec
        self._fx_seq: int = 0

        super().__init__(
            team_count=1,
            selection_enabled=False,
            auto_initialize=True,
        )

    def first_build_map(self) -> None:
        map_name = 'enemy_radar' if self.is_enemy else 'player_fleet'
        tmap = self.build_map(
            map_name,
            rows=self.core.size,
            cols=self.core.size,
            fog_enabled=False,
            hazards_enabled=False,
            default_move_cost=None,
            set_active=True,
        )
        tmap.add_visual_layer('board', z_index=0, default=CELL_WATER)
        tmap.add_visual_layer('icons', z_index=1, default=ICON_NONE)
        if self._init_tileset is not None:
            self.apply_tileset_spec(self._init_tileset)

    def first_spawn(self) -> None:
        self.sync_from_core()

    def apply_tileset_spec(self, spec: dict[str, Any]) -> None:
        self._init_tileset = spec
        ts_cfg = spec.get('tileset', spec)
        for layer_name, raw_tiles in ts_cfg.get('layers', {}).items():
            if layer_name in self.map.visual_layers and isinstance(raw_tiles, dict):
                tiles = {int(tid): val for tid, val in raw_tiles.items()}
                self.map.set_layer_tileset(layer_name, tiles)

    def spawn_boom(self, row: int, col: int, scale: float = 1.6) -> None:
        self._fx_seq += 1
        boom = TileGameObject(
            entity_id=f'boom_{id(self)}_{self._fx_seq}',
            kind='explosion',
            is_effect=True,
            row=float(row),
            col=float(col),
            scale=scale,
            assets={'boom': 'explosion'},
            initial_state='boom',
        )
        self.spawn(boom)

    def sync_from_core(self) -> None:
        state = self.core.enemy_board if self.is_enemy else self.core.player_board
        show_ships = (not self.is_enemy) or (self.core.phase == 'over')

        for r in range(self.core.size):
            for c in range(self.core.size):
                pos = (r, c)
                ship = state.cell_to_ship.get(pos)

                if pos in state.hits:
                    cell_type = CELL_SUNK if (ship and ship.is_sunk) else CELL_HIT
                    icon_type = ICON_FIRE
                elif pos in state.misses:
                    cell_type = CELL_WATER
                    icon_type = ICON_MISS
                elif show_ships and ship is not None:
                    cell_type = CELL_SHIP
                    icon_type = ICON_NONE
                else:
                    cell_type = CELL_WATER
                    icon_type = ICON_NONE

                self.map.set_tile('board', r, c, cell_type)
                self.map.set_tile('icons', r, c, icon_type)

        # Предпросмотр корабля «в руке» на своём поле во время расстановки
        if (
            not self.is_enemy
            and self.core.phase == 'setup'
            and self.core.holding_length is not None
            and self.core.hover_cell is not None
        ):
            hr, hc = self.core.hover_cell
            valid = state.can_place_ship(hr, hc, self.core.holding_length, self.core.holding_horizontal)
            preview_id = CELL_PREVIEW_OK if valid else CELL_PREVIEW_BAD
            for r, c in state.get_ship_cells(hr, hc, self.core.holding_length, self.core.holding_horizontal):
                if 0 <= r < self.core.size and 0 <= c < self.core.size:
                    self.map.set_tile('board', r, c, preview_id)
