from __future__ import annotations

from typing import Any

from kivy.clock import Clock
from kivy.core.audio import SoundLoader
from kivy.event import EventDispatcher
from kivy.properties import BooleanProperty, DictProperty, StringProperty

from asset_kit.asset_cache import CacheScope
from asset_kit.manager.asset_manager import AssetManager
from model.battleship_core import BattleshipCore
from model.battleship_world import BattleshipBoardWorld


class BattleshipViewModel(EventDispatcher):
    """ViewModel Морского боя: управляет расстановкой флота, ходами и таймером бота."""

    player_ships_text = StringProperty('010')
    enemy_ships_text = StringProperty('010')
    face_icon = StringProperty('emoticon-happy-outline')
    status_key = StringProperty('battleship.status.setup')
    status_args = DictProperty({})
    is_setup_phase = BooleanProperty(True)
    can_start_battle = BooleanProperty(True)
    has_holding_ship = BooleanProperty(False)

    mode = StringProperty('dark')
    seed = StringProperty('#0277BD')
    lang = StringProperty('en')

    __events__ = ('on_dialog', 'on_theme_changed')

    def __init__(self, assets: AssetManager, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.assets = assets
        self.lang = assets.lang or 'en'

        self._boom_pool: list[Any] = []
        self._boom_idx: int = 0
        base_boom = self.assets.load_sound('explosion')
        if base_boom is not None and getattr(base_boom, 'source', None):
            self._boom_pool = [
                snd for _ in range(3)
                if (snd := SoundLoader.load(base_boom.source)) is not None
            ]
        elif base_boom is not None:
            self._boom_pool = [base_boom]

        self._tilesets: dict[str, dict[str, Any]] = {
            'light': self.assets.load_tileset('battleship_light', scope=CacheScope.SHARED),
            'dark':  self.assets.load_tileset('battleship_dark', scope=CacheScope.SHARED),
        }

        self.core = BattleshipCore(size=10)
        self.player_world = BattleshipBoardWorld(
            self.core, is_enemy=False, tileset_spec=self._tilesets[self.mode]
        )
        self.enemy_world = BattleshipBoardWorld(
            self.core, is_enemy=True, tileset_spec=self._tilesets[self.mode]
        )
        self._bot_ev = None
        self._sync_ui()

    def on_dialog(self, kind: str, payload: dict[str, Any]) -> None:
        pass

    def on_theme_changed(self, seed: str, mode: str, bg_color: tuple[float, ...]) -> None:
        pass

    @property
    def current_bg_color(self) -> tuple[float, float, float, float]:
        raw = self._tilesets[self.mode].get('background_color', (0.04, 0.06, 0.10, 1.0))
        return tuple(raw)  # type: ignore[return-value]

    # ------------------------------------------------------------------ #
    #  Команды от View
    # ------------------------------------------------------------------ #

    def on_player_board_hover(self, row: int, col: int) -> None:
        if self.core.phase != 'setup' or self.core.holding_length is None:
            return
        if self.core.hover_cell != (row, col):
            self.core.hover_cell = (row, col)
            self.player_world.sync_from_core()

    def on_player_board_click(self, row: int, col: int, button: str = 'left') -> None:
        if self.core.phase != 'setup':
            return
        if button == 'right':
            if self.core.rotate_holding_ship():
                self.player_world.sync_from_core()
            return

        self.core.handle_setup_click(row, col)
        self.player_world.sync_from_core()
        self._sync_ui()

    def rotate_ship(self) -> None:
        if self.core.rotate_holding_ship():
            self.player_world.sync_from_core()

    def reshuffle_fleet(self) -> None:
        if self.core.reshuffle_player():
            self.player_world.sync_from_core()
            self._sync_ui()

    def start_battle(self) -> None:
        if self.core.start_battle():
            self.player_world.sync_from_core()
            self.enemy_world.sync_from_core()
            self._sync_ui()

    def on_enemy_board_click(self, row: int, col: int) -> None:
        if self._bot_ev is not None or self.core.phase == 'over':
            return

        res = self.core.player_shoot(row, col)
        if res == 'invalid':
            return

        self.enemy_world.sync_from_core()
        if res in ('hit', 'sunk', 'win'):
            self.enemy_world.spawn_boom(row, col, scale=2.2 if res in ('sunk', 'win') else 1.5)
            self._play_boom()

        self._sync_ui(last_player_res=res)

        if res == 'win':
            self._finish_game(won=True)
        elif res == 'miss':
            self._schedule_bot_turn()

    def set_language(self, new_lang: str) -> None:
        if new_lang and self.lang != new_lang:
            self.lang = new_lang
            self.assets.lang = new_lang

    def apply_theme(self, seed: str, mode: str) -> None:
        self.seed = seed
        self.mode = mode
        spec = self._tilesets[mode]
        self.player_world.apply_tileset_spec(spec)
        self.enemy_world.apply_tileset_spec(spec)
        self.dispatch('on_theme_changed', seed, mode, self.current_bg_color)

    def restart_game(self) -> None:
        if self._bot_ev is not None:
            self._bot_ev.cancel()
            self._bot_ev = None
        self.core.reset()
        self.player_world.reset_world(clear_layers=('board', 'icons'))
        self.enemy_world.reset_world(clear_layers=('board', 'icons'))
        self._sync_ui()

    # ------------------------------------------------------------------ #
    #  Ход бота и синхронизация состояния
    # ------------------------------------------------------------------ #

    def _schedule_bot_turn(self) -> None:
        if self._bot_ev is not None:
            self._bot_ev.cancel()
        self._bot_ev = Clock.schedule_once(self._execute_bot_turn, 0.45)

    def _execute_bot_turn(self, _dt: float) -> None:
        self._bot_ev = None
        r, c, res = self.core.bot_shoot()
        if res == 'invalid':
            return

        self.player_world.sync_from_core()
        if res in ('hit', 'sunk', 'lose'):
            self.player_world.spawn_boom(r, c, scale=2.2 if res in ('sunk', 'lose') else 1.5)
            self._play_boom()

        self._sync_ui(last_bot_res=res)

        if res == 'lose':
            self.enemy_world.sync_from_core()
            self._finish_game(won=False)
        elif res in ('hit', 'sunk'):
            self._schedule_bot_turn()

    def _play_boom(self) -> None:
        if not self._boom_pool:
            return
        for snd in self._boom_pool:
            if snd.state != 'play':
                snd.play()
                return
        snd = self._boom_pool[self._boom_idx]
        self._boom_idx = (self._boom_idx + 1) % len(self._boom_pool)
        snd.stop()
        snd.play()

    def _sync_ui(self, *, last_player_res: str = '', last_bot_res: str = '') -> None:
        self.player_ships_text = f'{self.core.player_board.alive_ships_count:03d}'
        self.enemy_ships_text = f'{self.core.enemy_board.alive_ships_count:03d}'

        self.is_setup_phase = (self.core.phase == 'setup')
        self.can_start_battle = self.core.is_fleet_ready
        self.has_holding_ship = (self.core.holding_length is not None)

        if self.core.phase == 'setup':
            self.face_icon = 'emoticon-happy-outline'
            if self.core.holding_length is not None:
                self.status_key = 'battleship.status.place_ship'
                self.status_args = {'size': self.core.holding_length}
            else:
                self.status_key = 'battleship.status.setup'
                self.status_args = {}
        elif self.core.phase == 'battle':
            if last_player_res == 'sunk':
                self.status_key = 'battleship.status.sunk_again'
            elif last_player_res == 'hit':
                self.status_key = 'battleship.status.hit_again'
            elif last_bot_res in ('hit', 'sunk'):
                self.status_key = 'battleship.status.bot_hit'
            elif self.core.player_turn:
                self.status_key = 'battleship.status.your_turn'
            else:
                self.status_key = 'battleship.status.bot_turn'
            self.status_args = {}
        else:
            self.face_icon = 'emoticon-cool-outline' if self.core.player_won else 'emoticon-dead-outline'
            self.status_key = 'battleship.status.win' if self.core.player_won else 'battleship.status.lose'
            self.status_args = {}

    def _finish_game(self, *, won: bool) -> None:
        Clock.schedule_once(
            lambda _dt: self.dispatch('on_dialog', 'result', {'won': won}),
            0.5,
        )
