from __future__ import annotations

from typing import Any

from kivy.clock import Clock
from kivy.event import EventDispatcher
from kivy.properties import BooleanProperty, DictProperty, NumericProperty, StringProperty

from asset_kit.manager.asset_manager import AssetManager
from app_games.tanks.model.tanks_world import (
    PlayerFireCommand,
    RestartTanksCommand,
    SetPlayerMoveCommand,
    TanksBoomEvent,
    TanksGameOverEvent,
    TanksStateChangedEvent,
    TanksWorld,
)


class TanksViewModel(EventDispatcher):
    """ViewModel «Танчиков»: связывает TanksWorld со свойствами интерфейса и уровнями."""

    score_text = StringProperty('0000')
    enemies_text = StringProperty('010')
    level_index = NumericProperty(1)
    level_key = StringProperty('level_1')
    display_blinking = BooleanProperty(False)
    face_icon = StringProperty('emoticon-happy-outline')
    status_key = StringProperty('tanks.status.playing')
    status_args = DictProperty({'lives': 3})

    mode = StringProperty('light')
    seed = StringProperty('#2E7D32')
    lang = StringProperty('en')

    __events__ = ('on_dialog', 'on_theme_changed')

    def __init__(self, assets: AssetManager, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.assets = assets
        self.lang = assets.lang or 'en'

        self._boom = self.assets.load_sound_pool('explosion', channels=4)

        bundle = self.assets.load_bundle('tanks')
        worlds_dict = bundle.get('worlds', {})
        self._levels: list[tuple[str, dict[str, Any]]] = list(worlds_dict.items())
        self._current_idx: int = 0

        self.world = TanksWorld()
        self.world.on(TanksStateChangedEvent, self._on_state_changed)
        self.world.on(TanksBoomEvent, self._on_boom)
        self.world.on(TanksGameOverEvent, self._on_game_over)

        self._load_level_at(0, keep_progress=False)

    def on_dialog(self, kind: str, payload: dict[str, Any]) -> None:
        pass

    def on_theme_changed(self, seed: str, mode: str, bg_color: tuple[float, ...]) -> None:
        pass

    @property
    def _active_tileset_key(self) -> str:
        return 'tanks_light' if self.mode == 'light' else 'tanks_dark'

    def _sync_active_tileset(self) -> None:
        if not self.world.maps:
            return
        ts_key = self._active_tileset_key
        if ts_key in self.world.map.tilesets and self.world.map.active_tileset != ts_key:
            self.world.map.set_tileset(ts_key)

    @property
    def current_bg_color(self) -> tuple[float, float, float, float]:
        if self.world.maps:
            ts_spec = self.world.map.tilesets.get(self._active_tileset_key, {})
            if isinstance(ts_spec, dict) and 'background_color' in ts_spec:
                return tuple(ts_spec['background_color'])  # type: ignore[return-value]
        return (0.04, 0.05, 0.07, 1.0)

    def _load_level_at(self, idx: int, *, keep_progress: bool = False) -> None:
        if not self._levels:
            return
        self._current_idx = idx % len(self._levels)
        lvl_key, lvl_spec = self._levels[self._current_idx]
        self.level_index = self._current_idx + 1
        self.level_key = lvl_key

        self.world.build(lvl_spec, keep_progress=keep_progress)
        self._sync_active_tileset()
        self._sync_initial_state()

    def next_level(self) -> None:
        """Переключиться на следующий уровень из ``tanks.world``, сохранив очки и жизни."""
        self._load_level_at(self._current_idx + 1, keep_progress=True)

    # ------------------------------------------------------------------ #
    #  Команды от View
    # ------------------------------------------------------------------ #

    def set_move_direction(self, direction: str | None) -> None:
        self.world.send_command(SetPlayerMoveCommand(direction=direction))

    def fire(self) -> None:
        self.world.send_command(PlayerFireCommand())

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
        if self._current_idx != 0 and self.world.game_over:
            self._load_level_at(0, keep_progress=False)
        else:
            self.world.send_command(RestartTanksCommand())

    # ------------------------------------------------------------------ #
    #  Реакция на события TanksWorld
    # ------------------------------------------------------------------ #

    def _sync_initial_state(self) -> None:
        self.score_text = f'{min(9999, self.world.score):04d}'
        rem = self.world._enemies_to_spawn + len(self.world.enemy_tanks)
        self.enemies_text = f'{rem:03d}'
        self.display_blinking = False
        self.face_icon = 'emoticon-happy-outline'
        self.status_key = 'tanks.status.playing'
        self.status_args = {'lives': self.world.lives}

    def _on_state_changed(self, ev: TanksStateChangedEvent) -> None:
        self.score_text = f'{min(9999, ev.score):04d}'
        self.enemies_text = f'{max(0, ev.enemies_remaining):03d}'

        if ev.step_event == 'reset':
            self.display_blinking = False
            self.face_icon = 'emoticon-happy-outline'

        if not self.world.game_over and not self.world.won:
            self.status_key = 'tanks.status.playing'
            self.status_args = {'lives': ev.lives}

    def _on_boom(self, _ev: TanksBoomEvent) -> None:
        self._boom.play()

    def _on_game_over(self, ev: TanksGameOverEvent) -> None:
        if ev.won and self._current_idx + 1 < len(self._levels):
            # Пройден не последний уровень — автоматически переходим на следующий
            self.status_key = 'tanks.status.win'
            self.status_args = {'score': ev.score}
            Clock.schedule_once(lambda _dt: self.next_level(), 0.75)
            return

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
