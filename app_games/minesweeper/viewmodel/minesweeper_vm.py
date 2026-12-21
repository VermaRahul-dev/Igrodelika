from __future__ import annotations

from typing import Any, Callable

from kivy.clock import Clock
from kivy.event import EventDispatcher
from kivy.properties import BooleanProperty, DictProperty, StringProperty

from asset_kit.manager.asset_manager import AssetManager
from game_kit.worlds.tile.tile_world_builder import TileWorldBuilder
from model.minesweeper_world import (
    BoardCellsChangedEvent,
    MinesweeperGameOverEvent,
    MinesweeperWorld,
    RevealCellCommand,
    ToggleFlagCommand,
)

WORLD_BUNDLE = 'minesweeper'


class MinesweeperViewModel(EventDispatcher):
    """ViewModel Сапёра: связывает MinesweeperWorld со свойствами интерфейса."""

    mines_text = StringProperty('032')
    timer_text = StringProperty('000')
    timer_blinking = BooleanProperty(False)
    face_icon = StringProperty('emoticon-happy-outline')
    status_key = StringProperty('status.ready')
    status_args = DictProperty({})
    theme_btn_text = StringProperty('Light')

    mode = StringProperty('light')
    seed = StringProperty('#37474F')
    preset_key = StringProperty('medium')
    lang = StringProperty('en')

    __events__ = ('on_dialog', 'on_theme_changed')

    def __init__(self, assets: AssetManager, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.assets = assets
        self.lang = assets.lang or 'en'

        bundle = self.assets.load_bundle(WORLD_BUNDLE)
        self._world_specs: dict[str, dict[str, Any]] = {
            str(wid): cfg
            for wid, cfg in bundle.get('worlds', {}).items()
            if isinstance(cfg, dict)
        }
        self.presets: dict[str, str] = {
            wid: str(cfg.get('label', wid))
            for wid, cfg in self._world_specs.items()
        }
        if self.preset_key not in self.presets and self.presets:
            self.preset_key = next(iter(self.presets))

        self._elapsed_seconds: int = 0
        self._timer_event = None
        self.world: MinesweeperWorld | None = None

        world = MinesweeperWorld()
        self._bind_world(world)
        TileWorldBuilder.build(self.world, self._world_specs[self.preset_key])
        self._sync_active_tileset()
        self._update_mines_text(self.world.core.remaining_mines)

    # ------------------------------------------------------------------ #
    #  Жизненный цикл подписок на мир
    # ------------------------------------------------------------------ #

    def _bind_world(self, world: MinesweeperWorld) -> None:
        self._unbind_world()
        self.world = world
        self.world.on(BoardCellsChangedEvent, self._on_board_changed)
        self.world.on(MinesweeperGameOverEvent, self._on_game_over_event)

    def _unbind_world(self) -> None:
        if self.world is not None and hasattr(self.world, 'off'):
            self.world.off(BoardCellsChangedEvent, self._on_board_changed)
            self.world.off(MinesweeperGameOverEvent, self._on_game_over_event)
        self.world = None

    def dispose(self) -> None:
        self._stop_timer()
        self._unbind_world()

    # ------------------------------------------------------------------ #
    #  События Kivy (заглушки для регистрации __events__)
    # ------------------------------------------------------------------ #

    def on_dialog(self, kind: str, payload: dict[str, Any]) -> None:
        pass

    def on_theme_changed(self, seed: str, mode: str, bg_color: tuple[float, ...]) -> None:
        pass

    @property
    def _active_tileset_key(self) -> str:
        return 'ms_dark' if self.mode == 'dark' else 'ms_light'

    def _sync_active_tileset(self) -> None:
        if self.world is None or not self.world.maps:
            return
        ts_key = self._active_tileset_key
        if ts_key in self.world.map.tilesets and self.world.map.active_tileset != ts_key:
            self.world.map.set_tileset(ts_key)

    @property
    def current_bg_color(self) -> tuple[float, float, float, float]:
        if self.world is not None and self.world.maps:
            ts_spec = self.world.map.tilesets.get(self._active_tileset_key, {})
            if isinstance(ts_spec, dict) and 'background_color' in ts_spec:
                return tuple(ts_spec['background_color'])  # type: ignore[return-value]
        return (0.25, 0.30, 0.35, 1.0)

    # ------------------------------------------------------------------ #
    #  Команды от View
    # ------------------------------------------------------------------ #

    def reveal_cell(self, row: int, col: int) -> None:
        if self.world is not None:
            self.world.send_command(RevealCellCommand(row=row, col=col))

    def toggle_flag(self, row: int, col: int) -> None:
        if self.world is not None:
            self.world.send_command(ToggleFlagCommand(row=row, col=col))

    def set_language(self, new_lang: str) -> None:
        if new_lang and self.lang != new_lang:
            self.lang = new_lang
            self.assets.lang = new_lang

    def _confirm_if_in_progress(
        self,
        dialog_kind: str,
        payload: dict[str, Any],
        action: Callable[[], None],
    ) -> None:
        if (
            self.world is not None
            and not self.world.core.first_click
            and not self.world.core.game_over
        ):
            self.dispatch('on_dialog', dialog_kind, payload)
            return
        action()

    def select_preset(self, key: str) -> None:
        if not key or key not in self.presets or key == self.preset_key:
            return
        self._confirm_if_in_progress(
            'confirm_size',
            {'new_key': key, 'prev_key': self.preset_key},
            lambda: self.apply_preset(key),
        )

    def apply_preset(self, key: str) -> None:
        if self.world is None or key not in self._world_specs:
            return
        self.preset_key = key
        self._reset_ui_indicators()
        TileWorldBuilder.build(self.world, self._world_specs[key])
        self._sync_active_tileset()
        self._update_mines_text(self.world.core.remaining_mines)

    def request_restart(self) -> None:
        self._confirm_if_in_progress('confirm_restart', {}, self.restart_game)

    def restart_game(self) -> None:
        if self.world is None:
            return
        self._reset_ui_indicators()
        self.world.clear(maps=False, clear_layers=('board', 'icons'))
        self.world.respawn()
        self._update_mines_text(self.world.core.remaining_mines)

    def _reset_ui_indicators(self) -> None:
        self._stop_timer()
        self._elapsed_seconds = 0
        self.face_icon = 'emoticon-happy-outline'
        self.timer_blinking = False
        self.timer_text = '000'
        self.status_key = 'status.ready'
        self.status_args = {}

    def toggle_theme_mode(self) -> None:
        self.apply_theme(self.seed, 'dark' if self.mode == 'light' else 'light')

    def apply_theme(self, seed: str, mode: str) -> None:
        self.seed = seed
        self.mode = mode
        self.theme_btn_text = 'Light' if mode == 'light' else 'Dark'

        self._sync_active_tileset()
        self.dispatch('on_theme_changed', seed, mode, self.current_bg_color)

    # ------------------------------------------------------------------ #
    #  Реакция на события мира и таймер
    # ------------------------------------------------------------------ #

    def _on_board_changed(self, ev: BoardCellsChangedEvent) -> None:
        self._update_mines_text(ev.remaining_mines)
        if ev.first_move and self._timer_event is None and self.world and not self.world.core.game_over:
            self._timer_event = Clock.schedule_interval(self._on_timer_tick, 1.0)

    def _on_game_over_event(self, ev: MinesweeperGameOverEvent) -> None:
        self._stop_timer()
        self.timer_blinking = True

        if ev.won:
            self.face_icon = 'emoticon-cool-outline'
            self.status_key = 'status.win'
            self.status_args = {'seconds': self._elapsed_seconds}
            Clock.schedule_once(lambda _dt: self._emit_result_dialog(True), 0.35)
        else:
            self.face_icon = 'emoticon-dead-outline'
            self.status_key = 'status.boom'
            self.status_args = {}
            Clock.schedule_once(lambda _dt: self._emit_result_dialog(False), 0.85)

    def _emit_result_dialog(self, won: bool) -> None:
        if self.world is None:
            return
        rows = self.world.map.rows
        cols = self.world.map.cols
        mines = int(self.world.metadata.get('mines', 0))
        core = self.world.core
        safe_total = rows * cols - mines
        opened_safe = len(core.revealed - core.mines)
        pct = int(round((opened_safe / max(1, safe_total)) * 100))

        mode_label_key = self.presets.get(self.preset_key, self.preset_key)
        self.dispatch('on_dialog', 'result', {
            'won': won,
            'mode_name': self.assets.tr(mode_label_key),
            'seconds': self._elapsed_seconds,
            'opened': opened_safe,
            'total': safe_total,
            'pct': pct,
        })

    def _stop_timer(self) -> None:
        if self._timer_event is not None:
            self._timer_event.cancel()
            self._timer_event = None

    def _on_timer_tick(self, _dt: float) -> None:
        if self.world is not None and not self.world.core.game_over:
            self._elapsed_seconds = min(999, self._elapsed_seconds + 1)
            self.timer_text = f'{self._elapsed_seconds:03d}'

    def _update_mines_text(self, remaining: int) -> None:
        val = max(-99, min(999, int(remaining)))
        self.mines_text = f'-{abs(val):02d}' if val < 0 else f'{val:03d}'
