from __future__ import annotations

from typing import Any

from kivy.clock import Clock
from kivy.event import EventDispatcher
from kivy.properties import DictProperty, NumericProperty, StringProperty

from asset_kit.asset_cache import CacheScope
from asset_kit.asset_manager import AssetManager
from model.pacman_world import (
    PacmanExplosionEvent,
    PacmanGameOverEvent,
    PacmanStateChangedEvent,
    PacmanWorld,
    RestartPacmanCommand,
    SetDirectionCommand,
)


class PacmanViewModel(EventDispatcher):
    """ViewModel для Pac-Man: преобразует события PacmanWorld в реактивные свойства UI."""

    score_text = StringProperty('0000')
    lives_count = NumericProperty(3)
    status_key = StringProperty('pacman.status.ready')
    status_args = DictProperty({})
    lang = StringProperty('en')

    __events__ = ('on_dialog',)

    def __init__(self, assets: AssetManager, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.assets = assets
        self.lang = assets.lang or 'en'
        self._last_direction: str = None

        self._boom = self.assets.load_sound('explosion')
        self._tileset: dict[str, Any] = self.assets.load_tileset(
            'pacman_classic', scope=CacheScope.SHARED
        )

        self.world = PacmanWorld(tileset_spec=self._tileset)
        self.world.on(PacmanStateChangedEvent, self._on_state_changed)
        self.world.on(PacmanExplosionEvent, self._on_explosion)
        self.world.on(PacmanGameOverEvent, self._on_game_over)

        self._sync_initial_state()

    def on_dialog(self, kind: str, payload: dict[str, Any]) -> None:
        """Default Kivy event handler for modal dialog requests."""

    @property
    def background_color(self) -> tuple[float, float, float, float]:
        raw = self._tileset.get('background_color', (0.04, 0.05, 0.08, 1.0))
        return tuple(raw)  # type: ignore[return-value]

    # ------------------------------------------------------------------ #
    #  Команды от View
    # ------------------------------------------------------------------ #

    def set_direction(self, direction: str) -> None:
        if direction != self._last_direction:
            self._last_direction = direction
            self.world.send_command(SetDirectionCommand(direction=direction))

    def set_language(self, new_lang: str) -> None:
        if new_lang and self.lang != new_lang:
            self.lang = new_lang
            self.assets.lang = new_lang

    def restart_game(self) -> None:
        self._last_direction = None
        self.world.send_command(RestartPacmanCommand())

    # ------------------------------------------------------------------ #
    #  Реакция на события PacmanWorld
    # ------------------------------------------------------------------ #

    def _sync_initial_state(self) -> None:
        core = self.world.core
        self.score_text = f'{core.score:04d}'
        self.lives_count = core.lives
        self.status_key = 'pacman.status.ready'
        self.status_args = {}

    def _on_state_changed(self, ev: PacmanStateChangedEvent) -> None:
        self.score_text = f'{ev.score:04d}'
        self.lives_count = ev.lives

        if ev.step_event == 'reset':
            self.status_key = 'pacman.status.ready'
            self.status_args = {}
        elif ev.fright_ticks > 0:
            self.status_key = 'pacman.status.power'
            self.status_args = {'ticks': ev.fright_ticks}
        else:
            self.status_key = 'pacman.status.playing'
            self.status_args = {'lives': ev.lives}

        if ev.step_event in ('reset', 'hit'):
            self._last_direction = None

    def _on_explosion(self, _ev: PacmanExplosionEvent) -> None:
        if self._boom is not None:
            self._boom.stop()
            self._boom.play()

    def _on_game_over(self, ev: PacmanGameOverEvent) -> None:
        self.status_key = 'pacman.status.win' if ev.won else 'pacman.status.over'
        self.status_args = {'score': ev.score}
        Clock.schedule_once(
            lambda _dt: self.dispatch(
                'on_dialog',
                'result',
                {'won': ev.won, 'score': ev.score},
            ),
            0.45,
        )
