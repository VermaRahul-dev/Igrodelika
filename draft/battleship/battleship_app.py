from __future__ import annotations

from kivy.config import Config
Config.set('input', 'mouse', 'mouse,disable_multitouch')

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp

from asset_kit.asset_manager import AssetManager
from game_engine.worlds import TileGameObject
from draft.battleship.model.battleship_core import BattleshipCore, BoardState
from ui import StyledBoxLayout, StyledLabel, Theme, UI
from ui.game.tilemap.old.styled_game_map import StyledGameMap
from ui.game.tilemap.old.tile_map_adapter import TileMapAdapter
from ui.widgets.styled_tool_bar import StyledToolBar


# Цвета клеток на слое 'board'
CELL_WATER = 0
CELL_SHIP = 1
CELL_HIT = 2
CELL_SUNK = 3

# Иконки на слое 'icons'
ICON_NONE = 0
ICON_MISS = 1
ICON_FIRE = 2


class BattleshipApp(App):
    def build(self):
        mgr = AssetManager.default()
        mgr.load_lang('ui')
        try:
            mgr.load_bundle('explosion')
        except FileNotFoundError:
            pass
        self._boom = mgr.load_sound('explosion')

        UI.apply_theme(Theme(seed='#0277BD', mode='dark'))

        self.core = BattleshipCore(size=10)
        self._bot_turn_pending = False

        root = StyledBoxLayout(
            orientation='vertical',
            size_x='fill',
            size_y='fill',
            padding='10dp',
            spacing='8dp',
        )

        # Верхняя панель
        top_bar = StyledToolBar(
            height=dp(48),
            tool_action=self._on_toolbar_action,
        )
        top_bar.add_tool(
            'New Game',
            icon='restart',
            tool_id='restart',
            style='outlined-button',
            auto_translate=False,
        )
        top_bar.add_tool(
            'Shuffle Fleet',
            icon='shuffle-variant',
            tool_id='shuffle',
            style='tonal-button',
            auto_translate=False,
        )
        root.add_widget(top_bar)

        # Строка статуса и счётчика кораблей
        hud = StyledBoxLayout(
            orientation='horizontal',
            align_items='center',
            style='surface-container',
            border_radius='10dp',
            padding=('14dp', '8dp'),
            size_x='fill',
            size_y='auto',
        )
        self.fleet_lbl = StyledLabel(
            text='You: 10 | Enemy: 10',
            style='title-small',
            halign='left',
            size_x='auto',
            size_y='auto',
        )
        hud.add_widget(self.fleet_lbl)
        hud.add_widget(StyledBoxLayout(size_x='fill', size_y=1))

        self.status_lbl = StyledLabel(
            text='Tap Enemy Radar to Fire!',
            style='body-medium',
            halign='right',
            size_x='auto',
            size_y='auto',
        )
        hud.add_widget(self.status_lbl)
        root.add_widget(hud)

        # Контейнер для двух полей (слева — наш флот, справа — радар врага)
        boards_row = StyledBoxLayout(
            orientation='horizontal',
            spacing='12dp',
            size_x='fill',
            size_y='fill',
        )
        root.add_widget(boards_row)

        # 1. Наше поле
        my_col = StyledBoxLayout(orientation='vertical', spacing='4dp', size_x='fill', size_y='fill')
        my_col.add_widget(StyledLabel(text='YOUR FLEET', style='label-medium', halign='center', size_y='auto'))
        self.my_adapter = self._create_board_adapter()
        self.my_map = StyledGameMap(
            adapter=self.my_adapter,
            cell_size=32,
            min_cell_size=16,
            max_cell_size=64,
            spacing=dp(1),
            auto_tick=True,
            scale_on_resize=True,
            size_x='fill',
            size_y='fill',
        )
        my_col.add_widget(self.my_map)
        boards_row.add_widget(my_col)

        # 2. Поле врага (кликабельное)
        enemy_col = StyledBoxLayout(orientation='vertical', spacing='4dp', size_x='fill', size_y='fill')
        enemy_col.add_widget(StyledLabel(text='ENEMY WATERS', style='label-medium', halign='center', size_y='auto'))
        self.enemy_adapter = self._create_board_adapter()
        self.enemy_map = StyledGameMap(
            adapter=self.enemy_adapter,
            cell_size=32,
            min_cell_size=16,
            max_cell_size=64,
            spacing=dp(1),
            auto_tick=True,
            scale_on_resize=True,
            cell_tap=self._on_enemy_cell_tap,
            size_x='fill',
            size_y='fill',
        )
        enemy_col.add_widget(self.enemy_map)
        boards_row.add_widget(enemy_col)

        self._sync_all()
        return root

    def _create_board_adapter(self) -> TileMapAdapter:
        adapter = TileMapAdapter.create(
            rows=self.core.size,
            cols=self.core.size,
            fog_enabled=False,
        )
        adapter.add_layer(
            'board',
            default=CELL_WATER,
            colors={
                CELL_WATER: (0.08, 0.22, 0.36, 1.0),  # Вода
                CELL_SHIP:  (0.45, 0.52, 0.60, 1.0),  # Наш целый корабль
                CELL_HIT:   (0.92, 0.45, 0.15, 1.0),  # Подбитая палуба
                CELL_SUNK:  (0.75, 0.16, 0.16, 1.0),  # Потопленный корабль
            },
        )
        adapter.add_layer(
            'icons',
            default=ICON_NONE,
            textures={
                ICON_MISS: ('mdi:water-circle', (0.55, 0.78, 0.95, 0.85)),
                ICON_FIRE: ('mdi:fire',         (1.00, 0.88, 0.20, 1.0)),
            },
        )
        adapter.add_layer(
            'vfx',
            kind='object',
            z_index=10,
            auto_clean=True,
        )
        return adapter

    def _on_toolbar_action(self, tool_id: str) -> None:
        if tool_id == 'restart':
            self._bot_turn_pending = False
            self.core.reset()
            self._sync_all()
            self.status_lbl.text = 'Tap Enemy Radar to Fire!'
        elif tool_id == 'shuffle':
            if self.core.reshuffle_player():
                self._sync_all()
                self.status_lbl.text = 'Fleet shuffled! Tap Enemy Radar.'
            else:
                self.status_lbl.text = 'Cannot shuffle after battle started!'

    def _on_enemy_cell_tap(self, _game_map, row: int, col: int) -> None:
        if self._bot_turn_pending or self.core.game_over:
            return

        res = self.core.player_shoot(row, col)
        if res == 'invalid':
            return

        if res in ('hit', 'sunk', 'win'):
            self._spawn_boom(self.enemy_adapter, row, col)

        self._sync_all()

        if res == 'win':
            self.status_lbl.text = 'VICTORY! Enemy fleet destroyed!'
            return

        if res in ('hit', 'sunk'):
            # При попадании игрок бьёт ещё раз
            self.status_lbl.text = 'SUNK! Fire again!' if res == 'sunk' else 'HIT! Fire again!'
            return

        # При промахе ход переходит боту через небольшую паузу
        self.status_lbl.text = 'Miss! Enemy aiming...'
        self._bot_turn_pending = True
        Clock.schedule_once(self._execute_bot_turn, 0.45)

    def _execute_bot_turn(self, _dt: float) -> None:
        if self.core.game_over:
            self._bot_turn_pending = False
            return

        r, c, res = self.core.bot_shoot()
        if res in ('hit', 'sunk', 'lose'):
            self._spawn_boom(self.my_adapter, r, c)

        self._sync_all()

        if res == 'lose':
            self._bot_turn_pending = False
            self.status_lbl.text = 'DEFEAT! Your fleet is sunk!'
            return

        if res in ('hit', 'sunk'):
            # Бот попал и стреляет снова
            self.status_lbl.text = 'Enemy hit your ship!'
            Clock.schedule_once(self._execute_bot_turn, 0.45)
        else:
            self._bot_turn_pending = False
            self.status_lbl.text = 'Enemy missed! Your turn.'

    def _spawn_boom(self, adapter: TileMapAdapter, row: int, col: int) -> None:
        if self._boom:
            self._boom.stop()
            self._boom.seek(0)
            self._boom.play()

        boom = TileGameObject(
            entity_id=f'boom_{id(adapter)}_{row}_{col}',
            kind='explosion',
            entity_type='effect',
            layer='vfx',
            is_effect=True,
            auto_remove=True,
            row=float(row),
            col=float(col),
            scale=1.4,
            assets='explosion',
        )
        adapter.tile_map.add_object(boom)
        adapter.notify_data_changed()

    def _sync_all(self) -> None:
        self._render_board(self.my_adapter, self.core.player_board, show_ships=True)
        self._render_board(self.enemy_adapter, self.core.enemy_board, show_ships=self.core.game_over)
        self.fleet_lbl.text = (
            f'You: {self.core.player_board.alive_ships_count} | '
            f'Enemy: {self.core.enemy_board.alive_ships_count}'
        )

    def _render_board(self, adapter: TileMapAdapter, state: BoardState, show_ships: bool) -> None:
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

                adapter.set_cell('board', r, c, cell_type)
                adapter.set_cell('icons', r, c, icon_type)

        adapter.notify_data_changed()


if __name__ == '__main__':
    BattleshipApp().run()
