from __future__ import annotations

from typing import Any

from kivy.clock import Clock
from kivy.event import EventDispatcher
from kivy.properties import BooleanProperty, DictProperty, StringProperty

from asset_kit.asset_cache import CacheScope
from asset_kit.asset_manager import AssetManager
from model.tanks_world import (
    PlayerFireCommand,
    RestartTanksCommand,
    SetPlayerMoveCommand,
    TanksBoomEvent,
    TanksGameOverEvent,
    TanksStateChangedEvent,
    TanksWorld,
)


class TanksViewModel(EventDispatcher):
    """ViewModel «Танчиков»: связывает TanksWorld со свойствами интерфейса."""

    score_text = StringProperty('0000')
    enemies_text = StringProperty('012')
    display_blinking = BooleanProperty(False)
    face_icon = StringProperty('emoticon-happy-outline')
    status_key = StringProperty('tanks.status.playing')
    status_args = DictProperty({'lives': 3})

    mode = StringProperty('dark')
    seed = StringProperty('#2E7D32')
    lang = StringProperty('en')

    __events__ = ('on_dialog', 'on_theme_changed')

    def __init__(self, assets: AssetManager, **kwargs: Any):
        super().__init__(**kwargs)
        self.assets = assets
        self.lang = assets.lang or 'en'

        self._boom = self.assets.load_sound_pool('explosion', channels=4)
        self._tilesets: dict[str, dict[str, Any]] = {
            'light': self.assets.load_tileset('tanks_light', scope=CacheScope.SHARED),
            'dark':  self.assets.load_tileset('tanks_dark', scope=CacheScope.SHARED),
        }

        self.world = TanksWorld(tileset_spec=self._tilesets[self.mode])
        self.world.on(TanksStateChangedEvent, self._on_state_changed)
        self.world.on(TanksBoomEvent, self._on_boom)
        self.world.on(TanksGameOverEvent, self._on_game_over)

        self._sync_initial_state()

    def on_dialog(self, kind: str, payload: dict[str, Any]):
        pass

    def on_theme_changed(self, seed: str, mode: str, bg_color: tuple[float, ...]):
        pass

    @property
    def current_bg_color(self) -> tuple[float, float, float, float]:
        raw = self._tilesets[self.mode].get('background_color', (0.04, 0.05, 0.07, 1.0))
        return tuple(raw)  # type: ignore[return-value]

    def set_move_direction(self, direction: str | None):
        self.world.send_command(SetPlayerMoveCommand(direction=direction))

    def fire(self):
        self.world.send_command(PlayerFireCommand())

    def set_language(self, new_lang: str):
        if new_lang and self.lang != new_lang:
            self.lang = new_lang
            self.assets.lang = new_lang

    def apply_theme(self, seed: str, mode: str):
        self.seed = seed
        self.mode = mode
        self.world.apply_tileset_spec(self._tilesets[mode])
        self.dispatch('on_theme_changed', seed, mode, self.current_bg_color)

    def restart_game(self):
        self.display_blinking = False
        self.face_icon = 'emoticon-happy-outline'
        self.world.send_command(RestartTanksCommand())

    def _sync_initial_state(self):
        self.score_text = f'{min(9999, self.world.score):04d}'
        rem = self.world._enemies_to_spawn + len(self.world.enemy_tanks)
        self.enemies_text = f'{rem:03d}'
        self.display_blinking = False
        self.face_icon = 'emoticon-happy-outline'
        self.status_key = 'tanks.status.playing'
        self.status_args = {'lives': self.world.lives}

    def _on_state_changed(self, ev: TanksStateChangedEvent):
        self.score_text = f'{min(9999, ev.score):04d}'
        self.enemies_text = f'{max(0, ev.enemies_remaining):03d}'

        if ev.step_event == 'reset':
            self.display_blinking = False
            self.face_icon = 'emoticon-happy-outline'

        if not self.world.game_over and not self.world.won:
            self.status_key = 'tanks.status.playing'
            self.status_args = {'lives': ev.lives}

    def _on_boom(self, _ev: TanksBoomEvent):
        self._boom.play()

    def _on_game_over(self, ev: TanksGameOverEvent):
        self.display_blinking = True
        self.face_icon = 'emoticon-cool-outline' if ev.won else 'emoticon-dead-outline'
        self.status_key = 'tanks.status.win' if ev.won else 'tanks.status.over'
        self.status_args = {'score': ev.score}
        Clock.schedule_once(
            lambda _dt: self.dispatch(
                'on_dialog',
                'result',
                {'won': ev.won, 'score': ev.score},
            ),
            0.5,
        )
