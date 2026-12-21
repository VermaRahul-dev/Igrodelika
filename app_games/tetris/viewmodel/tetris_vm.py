from __future__ import annotations

from typing import Any

from kivy.clock import Clock
from kivy.core.audio import SoundLoader
from kivy.event import EventDispatcher
from kivy.properties import BooleanProperty, DictProperty, StringProperty

from asset_kit.asset_cache import CacheScope
from asset_kit.manager.asset_manager import AssetManager
from game_kit.worlds.tile.tile_world_builder import TileWorldBuilder
from app_games.tetris.model.tetris_world import (
    HardDropCommand,
    MoveTetrisCommand,
    RestartTetrisCommand,
    RotateTetrisCommand,
    SoftDropCommand,
    TetrisGameOverEvent,
    TetrisStateChangedEvent,
    TetrisWorld,
)


class TetrisViewModel(EventDispatcher):
    """ViewModel Тетриса: связывает TetrisWorld со свойствами интерфейса."""

    score_text = StringProperty('000000')
    lines_text = StringProperty('000000')
    display_blinking = BooleanProperty(False)
    face_icon = StringProperty('emoticon-happy-outline')
    status_key = StringProperty('tetris.status.playing')
    status_args = DictProperty({'level': 1})

    mode = StringProperty('dark')
    seed = StringProperty('#5E35B1')
    lang = StringProperty('en')

    __events__ = ('on_dialog', 'on_theme_changed')

    def __init__(self, assets: AssetManager, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.assets = assets
        self.lang = assets.lang or 'en'

        manifest = self.assets.load_world_bundle('tetris')
        self.world = TetrisWorld()
        TileWorldBuilder.build(
            self.world,
            manifest,
            default_tileset=f'tetris_{self.mode}',
        )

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
            'light': self.assets.load_tileset('tetris_light', scope=CacheScope.SHARED),
            'dark':  self.assets.load_tileset('tetris_dark', scope=CacheScope.SHARED),
        }

        self.world.on(TetrisStateChangedEvent, self._on_state_changed)
        self.world.on(TetrisGameOverEvent, self._on_game_over)

        self._sync_initial_state()

    def on_dialog(self, kind: str, payload: dict[str, Any]) -> None:
        pass

    def on_theme_changed(self, seed: str, mode: str, bg_color: tuple[float, ...]) -> None:
        pass

    @property
    def current_bg_color(self) -> tuple[float, float, float, float]:
        raw = self._tilesets[self.mode].get('background_color', (0.04, 0.05, 0.08, 1.0))
        return tuple(raw)  # type: ignore[return-value]

    # ------------------------------------------------------------------ #
    #  Команды от View
    # ------------------------------------------------------------------ #

    def move_left(self) -> None:
        self.world.send_command(MoveTetrisCommand(dc=-1))

    def move_right(self) -> None:
        self.world.send_command(MoveTetrisCommand(dc=1))

    def rotate(self) -> None:
        self.world.send_command(RotateTetrisCommand())

    def soft_drop(self) -> None:
        self.world.send_command(SoftDropCommand())

    def hard_drop(self) -> None:
        self.world.send_command(HardDropCommand())

    def set_language(self, new_lang: str) -> None:
        if new_lang and self.lang != new_lang:
            self.lang = new_lang
            self.assets.lang = new_lang

    def apply_theme(self, seed: str, mode: str) -> None:
        self.seed = seed
        self.mode = mode
        self.world.set_tileset(f'tetris_{mode}')
        self.dispatch('on_theme_changed', seed, mode, self.current_bg_color)

    def restart_game(self) -> None:
        self.display_blinking = False
        self.face_icon = 'emoticon-happy-outline'
        self.world.send_command(RestartTetrisCommand())

    # ------------------------------------------------------------------ #
    #  Реакция на события TetrisWorld
    # ------------------------------------------------------------------ #

    def _sync_initial_state(self) -> None:
        core = self.world.core
        self.score_text = f'{min(999999, core.score):06d}'
        self.lines_text = f'{min(999999, core.lines):06d}'
        self.display_blinking = False
        self.face_icon = 'emoticon-happy-outline'
        self.status_key = 'tetris.status.playing'
        self.status_args = {'level': core.level}

    def _play_clear_sound(self) -> None:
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

    def _on_state_changed(self, ev: TetrisStateChangedEvent) -> None:
        self.score_text = f'{min(999999, ev.score):06d}'
        self.lines_text = f'{min(999999, ev.lines):06d}'

        if ev.cleared_count > 0:
            self._play_clear_sound()

        if ev.step_event == 'reset':
            self.display_blinking = False
            self.face_icon = 'emoticon-happy-outline'

        if ev.step_event != 'over':
            self.status_key = 'tetris.status.playing'
            self.status_args = {'level': ev.level}

    def _on_game_over(self, ev: TetrisGameOverEvent) -> None:
        self._play_clear_sound()
        self.display_blinking = True
        self.face_icon = 'emoticon-dead-outline'
        self.status_key = 'tetris.status.over'
        self.status_args = {'score': ev.score}
        Clock.schedule_once(
            lambda _dt: self.dispatch(
                'on_dialog',
                'result',
                {'score': ev.score, 'lines': ev.lines},
            ),
            0.45,
        )
