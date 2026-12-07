from __future__ import annotations

from typing import Any

from kivy.clock import Clock
from kivy.core.audio import SoundLoader
from kivy.event import EventDispatcher
from kivy.properties import BooleanProperty, DictProperty, StringProperty

from asset_kit.manager.asset_manager import AssetManager
from app_games.arkanoid.model.arkanoid_world import (
    ArkanoidExplosionEvent,
    ArkanoidGameOverEvent,
    ArkanoidStateChangedEvent,
    ArkanoidWorld,
    LaunchBallCommand,
    MovePaddleCommand,
    RestartArkanoidCommand,
)


class ArkanoidViewModel(EventDispatcher):
    """ViewModel Арканоида: связывает ArkanoidWorld со свойствами интерфейса."""

    score_text = StringProperty('0000')
    lives_text = StringProperty('003')
    display_blinking = BooleanProperty(False)
    face_icon = StringProperty('emoticon-happy-outline')
    status_key = StringProperty('arkanoid.status.ready')
    status_args = DictProperty({})

    mode = StringProperty('dark')
    seed = StringProperty('#00897B')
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
                snd for _ in range(4)
                if (snd := SoundLoader.load(base_boom.source)) is not None
            ]
        elif base_boom is not None:
            self._boom_pool = [base_boom]

        self.world = ArkanoidWorld()
        self.world.on(ArkanoidStateChangedEvent, self._on_state_changed)
        self.world.on(ArkanoidExplosionEvent, self._on_explosion)
        self.world.on(ArkanoidGameOverEvent, self._on_game_over)

        self.world.build(self.assets.load_world_bundle('arkanoid'))
        self._sync_active_tileset()
        self._sync_initial_state()

    def on_dialog(self, kind: str, payload: dict[str, Any]) -> None:
        pass

    def on_theme_changed(self, seed: str, mode: str, bg_color: tuple[float, ...]) -> None:
        pass

    @property
    def _active_tileset_key(self) -> str:
        return 'arkanoid_light' if self.mode == 'light' else 'arkanoid_dark'

    def _sync_active_tileset(self) -> None:
        if not self.world.maps:
            return
        ts_key = self._active_tileset_key
        if ts_key in self.world.map.tilesets and self.world.map.active_tileset != ts_key:
            self.world.map.set_tileset(ts_key)
            self.world._update_actor_tints()

    @property
    def current_bg_color(self) -> tuple[float, float, float, float]:
        if self.world.maps:
            ts_spec = self.world.map.tilesets.get(self._active_tileset_key, {})
            if isinstance(ts_spec, dict) and 'background_color' in ts_spec:
                return tuple(ts_spec['background_color'])  # type: ignore[return-value]
        return (0.03, 0.04, 0.06, 1.0)

    # ------------------------------------------------------------------ #
    #  Команды от View
    # ------------------------------------------------------------------ #

    def set_move_direction(self, move_dir: float) -> None:
        self.world.set_move_direction(move_dir)

    def move_paddle_to(self, target_col: float) -> None:
        self.world.send_command(MovePaddleCommand(target_col=target_col))

    def launch_ball(self) -> None:
        self.world.send_command(LaunchBallCommand())

    def set_language(self, new_lang: str) -> None:
        if new_lang and self.lang != new_lang:
            self.lang = new_lang
            self.assets.lang = new_lang

    def apply_theme(self, seed: str, mode: str) -> None:
        self.seed = seed
        self.mode = mode
        self._sync_active_tileset()
        self.dispatch('on_theme_changed', seed, mode, self.current_bg_color)

    def restart_game(self) -> None:
        self.display_blinking = False
        self.face_icon = 'emoticon-happy-outline'
        self.world.send_command(RestartArkanoidCommand())

    # ------------------------------------------------------------------ #
    #  Реакция на события ArkanoidWorld
    # ------------------------------------------------------------------ #

    def _sync_initial_state(self) -> None:
        core = self.world.core
        self.score_text = f'{min(9999, core.score):04d}'
        self.lives_text = f'{max(0, core.lives):03d}'
        self.display_blinking = False
        self.face_icon = 'emoticon-happy-outline'
        self.status_key = 'arkanoid.status.ready'
        self.status_args = {}

    def _format_active_bonuses(self, timers: tuple[tuple[str, int], ...]) -> str:
        if not timers:
            return ''
        parts = [f'{self.assets.tr(f"arkanoid.bonus.{k}")}: {sec}s' for k, sec in timers]
        return ' • ' + ' | '.join(parts)

    def _on_state_changed(self, ev: ArkanoidStateChangedEvent) -> None:
        self.score_text = f'{min(9999, ev.score):04d}'
        self.lives_text = f'{max(0, ev.lives):03d}'

        if ev.step_event == 'reset':
            self.display_blinking = False
            self.face_icon = 'emoticon-happy-outline'
            self.status_key = 'arkanoid.status.ready'
            self.status_args = {}
        elif not ev.launched:
            self.status_key = 'arkanoid.status.ready'
            self.status_args = {}
        else:
            bonuses_str = self._format_active_bonuses(ev.active_timers)
            self.status_key = 'arkanoid.status.playing'
            self.status_args = {'lives': f'{ev.lives}{bonuses_str}'}

    def _on_explosion(self, _ev: ArkanoidExplosionEvent) -> None:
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

    def _on_game_over(self, ev: ArkanoidGameOverEvent) -> None:
        self.display_blinking = True
        self.face_icon = 'emoticon-cool-outline' if ev.won else 'emoticon-dead-outline'
        self.status_key = 'arkanoid.status.win' if ev.won else 'arkanoid.status.over'
        self.status_args = {'score': ev.score}
        Clock.schedule_once(
            lambda _dt: self.dispatch(
                'on_dialog',
                'result',
                {'won': ev.won, 'score': ev.score},
            ),
            0.45,
        )
