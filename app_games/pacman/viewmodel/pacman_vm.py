from __future__ import annotations

from typing import Any

from kivy.clock import Clock
from kivy.event import EventDispatcher
from kivy.properties import DictProperty, NumericProperty, StringProperty

from asset_kit.manager.asset_manager import AssetManager
from app_games.pacman.model.pacman_world import (
    PacmanExplosionEvent,
    PacmanGameOverEvent,
    PacmanStateChangedEvent,
    PacmanWorld,
    RestartPacmanCommand,
    SetDirectionCommand,
)


class PacmanViewModel(EventDispatcher):
    """ViewModel для Pac-Man: управляет сменой уровней из ``pacman.world`` и состоянием UI."""

    score_text = StringProperty('0000')
    lives_count = NumericProperty(3)
    level_index = NumericProperty(1)
    level_key = StringProperty('level_1')
    status_key = StringProperty('pacman.status.ready')
    status_args = DictProperty({})
    lang = StringProperty('en')

    __events__ = ('on_dialog',)

    def __init__(self, assets: AssetManager, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.assets = assets
        self.lang = assets.lang or 'en'
        self._last_direction: str | None = None

        self._boom = self.assets.load_sound('explosion')

        bundle = self.assets.load_bundle('pacman')
        worlds_dict = bundle.get('worlds', {})
        self._levels: list[tuple[str, dict[str, Any]]] = list(worlds_dict.items())
        self._current_idx: int = 0

        self.world = PacmanWorld()
        self.world.on(PacmanStateChangedEvent, self._on_state_changed)
        self.world.on(PacmanExplosionEvent, self._on_explosion)
        self.world.on(PacmanGameOverEvent, self._on_game_over)

        self._load_level_at(0, keep_progress=False)

    def on_dialog(self, kind: str, payload: dict[str, Any]) -> None:
        """Default Kivy event handler for modal dialog requests."""

    @property
    def background_color(self) -> tuple[float, float, float, float]:
        if self.world.maps:
            ts_name = self.world.map.active_tileset or 'pacman_classic'
            ts_spec = self.world.map.tilesets.get(ts_name, {})
            if isinstance(ts_spec, dict) and 'background_color' in ts_spec:
                return tuple(ts_spec['background_color'])  # type: ignore[return-value]
        return (0.04, 0.05, 0.08, 1.0)

    def _load_level_at(self, idx: int, *, keep_progress: bool = False) -> None:
        if not self._levels:
            return
        self._current_idx = idx % len(self._levels)
        lvl_key, lvl_spec = self._levels[self._current_idx]
        self.level_index = self._current_idx + 1
        self.level_key = lvl_key
        self._last_direction = None

        self.world.build(lvl_spec, keep_progress=keep_progress)
        self._sync_initial_state()

    def next_level(self) -> None:
        """Переключиться на следующий уровень из ``pacman.world``, сохранив очки и жизни."""
        self._load_level_at(self._current_idx + 1, keep_progress=True)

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
        if self._current_idx != 0 and self.world.core.game_over:
            self._load_level_at(0, keep_progress=False)
        else:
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
        if ev.won and self._current_idx + 1 < len(self._levels):
            # Пройден не последний уровень — автоматически переходим на следующий
            self.status_key = 'pacman.status.win'
            self.status_args = {'score': ev.score}
            Clock.schedule_once(lambda _dt: self.next_level(), 0.75)
            return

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
