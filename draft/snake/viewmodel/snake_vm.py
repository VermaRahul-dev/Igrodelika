from __future__ import annotations

from typing import Any

from kivy.clock import Clock
from kivy.event import EventDispatcher
from kivy.properties import BooleanProperty, DictProperty, StringProperty

from asset_kit.asset_cache import CacheScope
from asset_kit.asset_manager import AssetManager
from model.snake_world import (
    RestartSnakeCommand,
    SetSnakeDirectionCommand,
    SnakeExplosionEvent,
    SnakeGameOverEvent,
    SnakeStateChangedEvent,
    SnakeWorld,
)


class SnakeViewModel(EventDispatcher):
    """ViewModel Змейки: связывает SnakeWorld со свойствами интерфейса."""

    score_text = StringProperty('000')
    length_text = StringProperty('003')
    display_blinking = BooleanProperty(False)
    face_icon = StringProperty('emoticon-happy-outline')
    status_key = StringProperty('snake.status.playing')
    status_args = DictProperty({})

    mode = StringProperty('dark')
    seed = StringProperty('#2E7D32')
    lang = StringProperty('en')

    __events__ = ('on_dialog', 'on_theme_changed')

    def __init__(self, assets: AssetManager, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.assets = assets
        self.lang = assets.lang or 'en'
        self._last_direction: str | None = None

        self._boom = self.assets.load_sound('explosion')
        self._tilesets: dict[str, dict[str, Any]] = {
            'light': self.assets.load_tileset('snake_light', scope=CacheScope.SHARED),
            'dark':  self.assets.load_tileset('snake_dark', scope=CacheScope.SHARED),
        }

        self.world = SnakeWorld(rows=14, cols=14, tileset_spec=self._tilesets[self.mode])
        self.world.on(SnakeStateChangedEvent, self._on_state_changed)
        self.world.on(SnakeExplosionEvent, self._on_explosion)
        self.world.on(SnakeGameOverEvent, self._on_game_over)

        self._sync_initial_state()

    # ------------------------------------------------------------------ #
    #  События Kivy (заглушки для регистрации __events__)
    # ------------------------------------------------------------------ #

    def on_dialog(self, kind: str, payload: dict[str, Any]) -> None:
        pass

    def on_theme_changed(self, seed: str, mode: str, bg_color: tuple[float, ...]) -> None:
        pass

    @property
    def current_bg_color(self) -> tuple[float, float, float, float]:
        raw = self._tilesets[self.mode].get('background_color', (0.07, 0.09, 0.08, 1.0))
        return tuple(raw)  # type: ignore[return-value]

    # ------------------------------------------------------------------ #
    #  Команды от View
    # ------------------------------------------------------------------ #

    def set_direction(self, direction: str) -> None:
        if direction != self._last_direction:
            self._last_direction = direction
            self.world.send_command(SetSnakeDirectionCommand(direction=direction))

    def set_language(self, new_lang: str) -> None:
        if new_lang and self.lang != new_lang:
            self.lang = new_lang
            self.assets.lang = new_lang

    def apply_theme(self, seed: str, mode: str) -> None:
        self.seed = seed
        self.mode = mode
        self.world.apply_tileset_spec(self._tilesets[mode])
        self.dispatch('on_theme_changed', seed, mode, self.current_bg_color)

    def restart_game(self) -> None:
        self._last_direction = None
        self.display_blinking = False
        self.face_icon = 'emoticon-happy-outline'
        self.world.send_command(RestartSnakeCommand())

    # ------------------------------------------------------------------ #
    #  Реакция на события SnakeWorld
    # ------------------------------------------------------------------ #

    def _sync_initial_state(self) -> None:
        core = self.world.core
        self.score_text = f'{min(999, core.score):03d}'
        self.length_text = f'{min(999, len(core.snake)):03d}'
        self.display_blinking = False
        self.face_icon = 'emoticon-happy-outline'
        self.status_key = 'snake.status.playing'
        self.status_args = {'length': len(core.snake)}

    def _on_state_changed(self, ev: SnakeStateChangedEvent) -> None:
        self.score_text = f'{min(999, ev.score):03d}'
        self.length_text = f'{min(999, ev.length):03d}'

        if ev.step_event == 'reset':
            self._last_direction = None
            self.display_blinking = False
            self.face_icon = 'emoticon-happy-outline'

        self.status_key = 'snake.status.playing'
        self.status_args = {'length': ev.length}

    def _on_explosion(self, _ev: SnakeExplosionEvent) -> None:
        if self._boom is not None:
            self._boom.stop()
            self._boom.play()

    def _on_game_over(self, ev: SnakeGameOverEvent) -> None:
        self.display_blinking = True
        self.face_icon = 'emoticon-cool-outline' if ev.won else 'emoticon-dead-outline'
        self.status_key = 'snake.status.win' if ev.won else 'snake.status.over'
        self.status_args = {'score': ev.score}
        Clock.schedule_once(
            lambda _dt: self.dispatch(
                'on_dialog',
                'result',
                {'won': ev.won, 'score': ev.score},
            ),
            0.45,
        )
