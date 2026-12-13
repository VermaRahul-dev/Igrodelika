from __future__ import annotations

from typing import Any

from kivy.clock import Clock
from kivy.event import EventDispatcher
from kivy.properties import BooleanProperty, DictProperty, NumericProperty, StringProperty

from asset_kit.asset_cache import CacheScope
from asset_kit.manager.asset_manager import AssetManager
from app_games.sokoban.model.sokoban_world import (
    MovePlayerCommand,
    RestartLevelCommand,
    SelectLevelCommand,
    SetHeldDirectionCommand,
    SokobanLevelDeadlockEvent,
    SokobanLevelWinEvent,
    SokobanStateChangedEvent,
    SokobanWorld,
    UndoMoveCommand,
)


class SokobanViewModel(EventDispatcher):
    """ViewModel Сокобана: связывает SokobanWorld со свойствами интерфейса."""

    moves_text = StringProperty('000')
    pushes_text = StringProperty('000')
    face_icon = StringProperty('emoticon-happy-outline')
    status_key = StringProperty('sokoban.status.playing')
    status_args = DictProperty({'level': 1, 'total': 2})
    can_undo = BooleanProperty(False)
    selected_level = NumericProperty(0)

    mode = StringProperty('dark')
    seed = StringProperty('#F57C00')
    lang = StringProperty('en')

    __events__ = ('on_dialog', 'on_theme_changed')

    def __init__(self, assets: AssetManager, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.assets = assets
        self.lang = assets.lang or 'en'

        self._boom = self.assets.load_sound('explosion')

        bundle = self.assets.load_bundle('sokoban')
        worlds = bundle.get('worlds', {})
        self._tilesets: dict[str, dict[str, Any]] = {
            'light': self.assets.load_tileset('sokoban_light', scope=CacheScope.SHARED),
            'dark':  self.assets.load_tileset('sokoban_dark', scope=CacheScope.SHARED),
        }

        self.world = SokobanWorld(
            worlds_bundle=worlds,
            tileset_name=f'sokoban_{self.mode}',
        )
        self.world.on(SokobanStateChangedEvent, self._on_state_changed)
        self.world.on(SokobanLevelWinEvent, self._on_level_win)
        self.world.on(SokobanLevelDeadlockEvent, self._on_level_deadlock)

        self._sync_initial_state()

    def on_dialog(self, kind: str, payload: dict[str, Any]) -> None:
        pass

    def on_theme_changed(self, seed: str, mode: str, bg_color: tuple[float, ...]) -> None:
        pass

    @property
    def current_bg_color(self) -> tuple[float, float, float, float]:
        raw = self._tilesets[self.mode].get('background_color', (0.05, 0.06, 0.09, 1.0))
        return tuple(raw)  # type: ignore[return-value]

    # ------------------------------------------------------------------ #
    #  Команды от View
    # ------------------------------------------------------------------ #

    def move(self, dr: int, dc: int) -> None:
        """Одиночный шаг: свайп, тап, короткое нажатие."""
        self.world.send_command(MovePlayerCommand(dr=dr, dc=dc))

    def set_held_direction(self, dr: int, dc: int, active: bool) -> None:
        """Удержание клавиши: активное направление или сброс."""
        self.world.send_command(SetHeldDirectionCommand(dr=dr, dc=dc, active=active))

    def undo(self) -> None:
        self.world.send_command(UndoMoveCommand())

    def restart_level(self) -> None:
        self.face_icon = 'emoticon-happy-outline'
        self.world.send_command(RestartLevelCommand())

    def select_level(self, index: int) -> None:
        self.selected_level = index
        self.face_icon = 'emoticon-happy-outline'
        self.world.send_command(SelectLevelCommand(level_index=index))

    def next_level(self) -> None:
        if self.world.has_next_level:
            self.select_level(self.world.level_index + 1)

    def set_language(self, new_lang: str) -> None:
        if new_lang and self.lang != new_lang:
            self.lang = new_lang
            self.assets.lang = new_lang

    def apply_theme(self, seed: str, mode: str) -> None:
        self.seed = seed
        self.mode = mode
        self.world.set_tileset(f'sokoban_{mode}')
        self.dispatch('on_theme_changed', seed, mode, self.current_bg_color)

    # ------------------------------------------------------------------ #
    #  Реакция на события SokobanWorld
    # ------------------------------------------------------------------ #

    def _sync_initial_state(self) -> None:
        core = self.world.core
        remaining = len(core.targets - core.boxes)
        self.moves_text = f'{min(999, core.moves):03d}'
        self.pushes_text = f'{min(999, remaining):03d}'
        self.can_undo = core.can_undo
        self.selected_level = self.world.level_index
        self.status_key = 'sokoban.status.playing'
        self.status_args = {'level': self.world.level_index + 1, 'total': self.world.level_count}


    def _on_state_changed(self, ev: SokobanStateChangedEvent) -> None:
        self.moves_text = f'{min(999, ev.moves):03d}'
        self.pushes_text = f'{min(999, ev.boxes_remaining):03d}'
        self.can_undo = ev.can_undo
        self.selected_level = ev.level_index

        if ev.step_event not in ('win', 'deadlock'):
            self.face_icon = 'emoticon-happy-outline'
            self.status_key = 'sokoban.status.playing'
            self.status_args = {'level': ev.level_index + 1, 'total': ev.level_count}

    def _on_level_win(self, ev: SokobanLevelWinEvent) -> None:
        if self._boom is not None:
            self._boom.stop()
            self._boom.play()

        self.face_icon = 'emoticon-cool-outline'
        self.status_key = 'sokoban.status.win'
        self.status_args = {'level': ev.level_index + 1, 'moves': ev.moves}
        Clock.schedule_once(
            lambda _dt: self.dispatch(
                'on_dialog',
                'win',
                {
                    'level': ev.level_index + 1,
                    'moves': ev.moves,
                    'pushes': ev.pushes,
                    'has_next': ev.has_next,
                },
            ),
            0.45,
        )

    def _on_level_deadlock(self, ev: SokobanLevelDeadlockEvent) -> None:
        self.face_icon = 'emoticon-dead-outline'
        self.status_key = 'sokoban.status.deadlock'
        self.status_args = {'level': ev.level_index + 1}
        Clock.schedule_once(
            lambda _dt: self.dispatch(
                'on_dialog',
                'deadlock',
                {
                    'level': ev.level_index + 1,
                    'moves': ev.moves,
                    'pushes': ev.pushes,
                    'can_undo': ev.can_undo,
                },
            ),
            0.25,
        )