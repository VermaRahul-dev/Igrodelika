from __future__ import annotations

from asset_kit import get_assets
mgr = get_assets()

import math
import random

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.colorpicker import ColorPicker

from game_kit.worlds import TileGameObject
from draft.old.minesweeper_w.model.minesweeper_core import MinesweeperCore
from ui_kit import Theme, UI, StyledBoxLayout, StyledButton, StyledLabel
from asset_kit.manager.asset_manager import AssetManager
from ui_kit.game.tilemap.old.styled_game_map import StyledGameMap
from ui_kit.game.tilemap.old.tile_map_adapter import TileMapAdapter
from ui_kit.widgets.styled_dropdown import StyledDropdown
from ui_kit.dialogs.styled_popup import StyledConfirmDialog, StyledPopup
from ui_kit.widgets.styled_timer import StyledSegmentDisplay
from ui_kit.widgets.styled_tool_bar import StyledToolBar


BOARD_THEMES: dict[str, dict[str, tuple[float, float, float, float]]] = {
    'light': {
        'bg':       (0.25, 0.30, 0.35, 1.0),
        'closed':   (0.68, 0.74, 0.80, 1.0),
        'open':     (0.92, 0.94, 0.96, 1.0),
        'exploded': (0.92, 0.25, 0.25, 1.0),
        'mine':     (0.15, 0.18, 0.22, 1.0),
    },
    'dark': {
        'bg':       (0.08, 0.10, 0.12, 1.0),
        'closed':   (0.24, 0.29, 0.35, 1.0),
        'open':     (0.14, 0.17, 0.21, 1.0),
        'exploded': (0.85, 0.20, 0.20, 1.0),
        'mine':     (0.88, 0.90, 0.94, 1.0),
    },
}

NUMBER_COLORS_LIGHT: dict[int, tuple[float, float, float, float]] = {
    1: (0.10, 0.35, 0.90, 1.0),
    2: (0.12, 0.58, 0.22, 1.0),
    3: (0.85, 0.15, 0.15, 1.0),
    4: (0.08, 0.12, 0.55, 1.0),
    5: (0.55, 0.10, 0.10, 1.0),
    6: (0.05, 0.55, 0.58, 1.0),
    7: (0.15, 0.15, 0.18, 1.0),
    8: (0.45, 0.45, 0.48, 1.0),
}

NUMBER_COLORS_DARK: dict[int, tuple[float, float, float, float]] = {
    1: (0.42, 0.68, 1.00, 1.0),
    2: (0.40, 0.85, 0.50, 1.0),
    3: (1.00, 0.42, 0.42, 1.0),
    4: (0.60, 0.65, 1.00, 1.0),
    5: (0.95, 0.48, 0.55, 1.0),
    6: (0.35, 0.88, 0.90, 1.0),
    7: (0.88, 0.88, 0.92, 1.0),
    8: (0.65, 0.68, 0.72, 1.0),
}

BOARD_PRESETS: dict[str, tuple[str, int, int, int]] = {
    'small':  ('size.small',  9,  9,  10),
    'medium': ('size.medium', 14, 14, 32),
    'large':  ('size.large',  16, 24, 68),
    'huge':   ('size.huge',   20, 32, 125),
}

TOKEN_TO_ICON_ID: dict[str, int] = {
    'closed':        0,
    'empty':         0,
    **{f'number_{i}': i for i in range(1, 9)},
    'flag':          9,
    'wrong_flag':    10,
    'mine':          11,
    'mine_exploded': 12,
}


class MinesweeperApp(App):
    def build(self):
        mgr.load_lang('ui')
        mgr.load_bundle('explosion')
        self._boom = mgr.load_sound('explosion')

        self._lang = mgr.lang or 'en'
        self._seed = '#37474F'
        self._mode = 'light'
        UI.apply_theme(Theme(seed=self._seed, mode=self._mode))

        self._preset_key = 'medium'
        self._elapsed_seconds = 0
        self._timer_event = None
        self._result_popup: StyledPopup | None = None

        root = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_x='fill',
            size_y='fill',
            padding='10dp',
            spacing='8dp',
        )

        # Верхний тулбар: Размер карты | Правила | Язык | Тема
        top_bar = StyledToolBar(height=dp(48), tool_action=self._on_toolbar_action)

        self.size_dropdown = StyledDropdown(
            hint_text='toolbar.size_hint',
            trailing_icon='chevron-down',
            style='outlined-dropdown',
            size_hint=(None, None),
            width=dp(245),
            height=dp(38),
            auto_size=False,
            menu_width_mode='field',
            value=self._preset_key,
            items=[
                {'kind': 'section', 'text': 'size.section'},
                *[
                    {'text': preset_key, 'value': key}
                    for key, (preset_key, _, _, _) in BOARD_PRESETS.items()
                ],
            ],
            on_select=self._on_board_size_selected,
        )
        top_bar.add_widget(self.size_dropdown)

        self.rules_btn = top_bar.add_tool(
            'toolbar.rules',
            icon='help-circle-outline',
            tool_id='rules',
            style='text-button',
        )

        top_bar.add_divider()

        self.lang_dropdown = StyledDropdown(
            trailing_icon='chevron-down',
            style='outlined-dropdown',
            auto_translate=False,
            size_hint=(None, None),
            width=dp(88),
            height=dp(38),
            auto_size=False,
            menu_width_mode='field',
            value=self._lang,
            items=[
                {'text': 'HI', 'value': 'hi'},
                {'text': 'RU', 'value': 'ru'},
                {'text': 'EN', 'value': 'en'},
            ],
            on_select=lambda _dropdown, value, *_args: setattr(AssetManager.default(), 'lang', value),
        )
        top_bar.add_widget(self.lang_dropdown)

        self.theme_mode_btn = top_bar.add_tool(
            'Light',
            icon='theme-light-dark',
            tool_id='toggle_theme',
            style='outlined-button',
            auto_translate=False,
        )
        self.color_btn = top_bar.add_tool(
            'toolbar.color',
            icon='palette',
            tool_id='pick_color',
            style='outlined-button',
        )

        root.add_widget(top_bar)

        # Табло: Счётчик мин | Смайлик | Таймер
        hud = StyledBoxLayout(
            orientation='horizontal',
            align_items='center',
            style='surface-container',
            border_radius='10dp',
            padding=('14dp', '8dp'),
            spacing='12dp',
            size_x='fill',
            size_y='auto',
        )

        self.mines_display = StyledSegmentDisplay(
            display_text='000',
            render_mode='led_red',
            size_x=dp(110),
            size_y=dp(48),
        )
        hud.add_widget(self.mines_display)

        hud.add_widget(StyledBoxLayout(size_x='fill', size_y=1))

        self.face_btn = StyledButton(
            text='',
            icon='emoticon-happy-outline',
            icon_size='28dp',
            icon_gravity='center',
            style='tonal-button',
            size_x=dp(52),
            size_y=dp(48),
            on_release=lambda *a: self._request_restart(),
        )
        hud.add_widget(self.face_btn)

        hud.add_widget(StyledBoxLayout(size_x='fill', size_y=1))

        self.timer_display = StyledSegmentDisplay(
            display_text='000',
            render_mode='led_red',
            size_x=dp(110),
            size_y=dp(48),
        )
        hud.add_widget(self.timer_display)
        root.add_widget(hud)

        # Строка статуса с автоматическим переводом по text
        self.status_lbl = StyledLabel(
            text='status.ready',
            style='body-medium',
            halign='center',
            size_x='fill',
            size_y='auto',
        )
        root.add_widget(self.status_lbl)

        # Контейнер карты
        self.map_holder = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_x='fill',
            size_y='fill',
        )
        root.add_widget(self.map_holder)

        self._start_new_game()
        return root

    def _build_icon_visuals(self) -> dict[int, tuple[str, tuple[float, float, float, float]]]:
        num_palette = NUMBER_COLORS_DARK if self._mode == 'dark' else NUMBER_COLORS_LIGHT
        mine_color = BOARD_THEMES[self._mode]['mine']
        return {
            **{i: (f'mdi:numeric-{i}', num_palette[i]) for i in range(1, 9)},
            9:  ('mdi:flag',     (0.88, 0.16, 0.16, 1.0)),
            10: ('mdi:flag-off', (0.85, 0.15, 0.15, 1.0)),
            11: ('mdi:bomb',     mine_color),
            12: ('mdi:bomb',     (1.00, 1.00, 1.00, 1.0)),
        }

        
    # ------------------------------------------------------------------ #
    #  Выбор размера карты из StyledDropdown
    # ------------------------------------------------------------------ #

    def _on_board_size_selected(self, _dropdown, value, _item=None) -> None:
        key = value.get('value') if isinstance(value, dict) else value
        if not key or key not in BOARD_PRESETS or key == self._preset_key:
            return

        if not self.core.first_click and not self.core.game_over:
            prev_key = self._preset_key
            StyledConfirmDialog.show(
                title='confirm.size.title',
                message='confirm.size.msg',
                confirm_text='confirm.size.yes',
                cancel_text='confirm.size.no',
                on_confirm=lambda: self._apply_board_preset(key),
                on_cancel=lambda: setattr(self.size_dropdown, 'value', prev_key),
            )
            return

        self._apply_board_preset(key)

    def _apply_board_preset(self, preset_key: str) -> None:
        self._preset_key = preset_key
        self._start_new_game()

    # ------------------------------------------------------------------ #
    #  Управление темой (Light / Dark + Seed Color)
    # ------------------------------------------------------------------ #

    def _toggle_theme_mode(self) -> None:
        theme = UI.switch_mode()
        if theme is not None:
            self._mode = theme.mode
        else:
            self._mode = 'dark' if self._mode == 'light' else 'light'
            UI.apply_theme(Theme(seed=self._seed, mode=self._mode))

        self.theme_mode_btn.text = 'Light' if self._mode == 'light' else 'Dark'
        self._apply_board_palette()

    def _apply_new_theme(self, seed: str, mode: str) -> None:
        self._seed = seed
        self._mode = mode
        self.theme_mode_btn.text = 'Light' if mode == 'light' else 'Dark'
        UI.apply_theme(Theme(seed=self._seed, mode=self._mode))
        self._apply_board_palette()

    def _apply_board_palette(self) -> None:
        if not hasattr(self, 'adapter') or not hasattr(self, 'game_map'):
            return

        palette = BOARD_THEMES[self._mode]
        self.game_map.background_color = palette['bg']
        self.adapter.set_layer_visuals('board', {
            0: palette['closed'],
            1: palette['open'],
            2: palette['exploded'],
        })
        self.adapter.set_layer_visuals('icons', self._build_icon_visuals())

    def _open_color_picker(self) -> None:
        state = {'seed': self._seed, 'mode': self._mode}

        dialog_body = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_x='fill',
            size_y=dp(320),
            spacing=dp(10),
        )

        picker = ColorPicker(size_hint=(1, 1))
        try:
            picker.hex_color = self._seed
        except Exception:
            pass

        def _on_picker_color(_instance, rgba):
            r, g, b = (int(round(c * 255)) for c in rgba[:3])
            state['seed'] = f'#{r:02X}{g:02X}{b:02X}'

        picker.bind(color=_on_picker_color)
        dialog_body.add_widget(picker)

        mode_bar = BoxLayout(
            orientation='horizontal',
            size_hint_y=None,
            height=dp(40),
            spacing=dp(8),
        )

        btn_light = StyledButton(
            text='Light',
            auto_translate=False,
            style='tonal-button' if self._mode == 'light' else 'outlined-button',
            size_hint=(1, 1),
        )
        btn_dark = StyledButton(
            text='Dark',
            auto_translate=False,
            style='tonal-button' if self._mode == 'dark' else 'outlined-button',
            size_hint=(1, 1),
        )

        def _set_mode(mode_name: str):
            state['mode'] = mode_name
            btn_light.style = 'tonal-button' if mode_name == 'light' else 'outlined-button'
            btn_dark.style = 'tonal-button' if mode_name == 'dark' else 'outlined-button'

        btn_light.bind(on_release=lambda *_: _set_mode('light'))
        btn_dark.bind(on_release=lambda *_: _set_mode('dark'))
        mode_bar.add_widget(btn_light)
        mode_bar.add_widget(btn_dark)
        dialog_body.add_widget(mode_bar)

        StyledPopup(
            title='theme.title',
            show_close_button=True,
            size_x=dp(460),
            size_y='auto',
            content_widget=dialog_body,
            actions=[
                {'text': 'theme.cancel', 'style': 'text-button'},
                {
                    'text': 'theme.apply',
                    'style': 'button',
                    'on_release': lambda _p: self._apply_new_theme(state['seed'], state['mode']),
                },
            ],
        ).open()

    # ------------------------------------------------------------------ #
    #  Игровой цикл и инициализация двухслойной карты
    # ------------------------------------------------------------------ #

    def _request_restart(self) -> None:
        if not self.core.first_click and not self.core.game_over:
            StyledConfirmDialog.show(
                title='confirm.restart.title',
                message='confirm.restart.msg',
                confirm_text='confirm.restart.yes',
                cancel_text='confirm.restart.no',
                on_confirm=self._start_new_game,
            )
            return
        self._start_new_game()

    def _start_new_game(self) -> None:
        if self._timer_event is not None:
            self._timer_event.cancel()
            self._timer_event = None

        self._result_popup = None

        _, rows, cols, mines = BOARD_PRESETS[self._preset_key]
        self.core = MinesweeperCore(rows, cols, mines)
        self._elapsed_seconds = 0

        self.face_btn.icon = 'emoticon-happy-outline'
        self.mines_display.blinking = False
        self.timer_display.blinking = False
        self.timer_display.display_text = '000'
        self._update_mines_counter()
        self.status_lbl.text = 'status.ready'
        self.status_lbl.tr_args = {}

        palette = BOARD_THEMES[self._mode]

        if hasattr(self, 'adapter') and self.adapter.get_grid_size() == (rows, cols):
            self.adapter.tile_map.clear_objects()
            for r in range(rows):
                for c in range(cols):
                    self.adapter.set_cell('board', r, c, 0)
                    self.adapter.set_cell('icons', r, c, 0)
            self.adapter.tick(0.0)
            self.adapter.notify_data_changed()
            return

        self.adapter = TileMapAdapter.create(
            rows=rows,
            cols=cols,
            fog_enabled=False,
        )
        self.adapter.add_layer(
            'board',
            default=0,
            z_index=0,
            colors={
                0: palette['closed'],
                1: palette['open'],
                2: palette['exploded'],
            },
        )
        self.adapter.add_layer(
            'icons',
            default=0,
            z_index=1,
            textures=self._build_icon_visuals(),
        )
        self.adapter.add_layer(
            'vfx',
            kind='object',
            z_index=10,
            auto_clean=True,
        )

        self.map_holder.clear_widgets()
        self.game_map = StyledGameMap(
            adapter=self.adapter,
            cell_size=40,
            min_cell_size=22,
            max_cell_size=80,
            spacing=2,
            background_color=palette['bg'],
            selection_mode='none',
            box_select_button='none',
            auto_fit=True,
            auto_tick=True,
            scale_on_resize=True,
            cell_tap=self._on_cell_tap,
            cell_right_click=self._on_cell_flag,
            cell_long_press=self._on_cell_flag,
            size_x='fill',
            size_y='fill',
        )
        self.map_holder.add_widget(self.game_map)

    def _on_toolbar_action(self, tool_id: str) -> None:
        if tool_id == 'toggle_theme':
            self._toggle_theme_mode()
        elif tool_id == 'pick_color':
            self._open_color_picker()
        elif tool_id == 'rules':
            self._show_rules_popup()

    def _start_timer_if_needed(self) -> None:
        if self._timer_event is None and not self.core.game_over:
            self._timer_event = Clock.schedule_interval(self._on_timer_tick, 1.0)

    def _on_timer_tick(self, _dt: float) -> None:
        if self.core.game_over:
            return
        self._elapsed_seconds = min(999, self._elapsed_seconds + 1)
        self.timer_display.display_text = f'{self._elapsed_seconds:03d}'

    def _update_mines_counter(self) -> None:
        val = max(-99, min(999, self.core.remaining_mines))
        self.mines_display.display_text = f'-{abs(val):02d}' if val < 0 else f'{val:03d}'

    # ------------------------------------------------------------------ #
    #  Обработка ходов игрока
    # ------------------------------------------------------------------ #

    def _on_cell_tap(self, _game_map, row: int, col: int) -> None:
        if self.core.game_over:
            return

        was_first = self.core.first_click
        status, changed = self.core.reveal(row, col)
        if status == 'ignored':
            return

        if was_first:
            self._start_timer_if_needed()

        self._sync_cells(changed)
        self._update_mines_counter()

        if status == 'boom':
            self._handle_game_end(won=False, boom_cell=(row, col))
        elif status == 'win':
            self._handle_game_end(won=True)

    def _on_cell_flag(self, _game_map, row: int, col: int) -> None:
        if self.core.game_over:
            return
        changed = self.core.toggle_flag(row, col)
        if changed:
            self._sync_cells(changed)
            self._update_mines_counter()
    def _handle_game_end(self, won: bool, boom_cell: tuple[int, int] | None = None) -> None:
        if self._timer_event is not None:
            self._timer_event.cancel()
            self._timer_event = None

        self.timer_display.blinking = True
        if won:
            self.face_btn.icon = 'emoticon-cool-outline'
            self.status_lbl.text = 'status.win'
            self.status_lbl.tr_args = {'seconds': self._elapsed_seconds}
            Clock.schedule_once(lambda _dt: self._show_result_popup(won=True), 0.35)
        else:
            self.face_btn.icon = 'emoticon-dead-outline'
            self.status_lbl.text = 'status.boom'
            self.status_lbl.tr_args = {}
            if boom_cell is not None:
                self._spawn_explosion_effect(*boom_cell)
            Clock.schedule_once(lambda _dt: self._show_result_popup(won=False), 0.85)

    # ------------------------------------------------------------------ #
    #  Модальные окна (StyledPopup с автоматическим переводом по text)
    # ------------------------------------------------------------------ #

    def _show_result_popup(self, won: bool) -> None:
        preset_key, rows, cols, mines = BOARD_PRESETS[self._preset_key]
        safe_total = rows * cols - mines
        opened_safe = len(self.core.revealed - self.core.mines)
        progress_pct = int(round((opened_safe / max(1, safe_total)) * 100))

        mgr = AssetManager.default()
        mode_name = mgr.tr(preset_key) if mgr is not None else preset_key

        body = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_x='fill',
            size_y='auto',
            spacing=dp(6),
        )
        body.add_widget(StyledLabel(
            text='popup.result.mode',
            tr_args={'mode': mode_name},
            style='body-medium',
            size_x='fill',
            size_y='auto',
        ))
        body.add_widget(StyledLabel(
            text='popup.result.time',
            tr_args={'seconds': self._elapsed_seconds},
            style='body-medium',
            size_x='fill',
            size_y='auto',
        ))
        body.add_widget(StyledLabel(
            text='popup.result.progress',
            tr_args={'opened': opened_safe, 'total': safe_total, 'pct': progress_pct},
            style='body-medium',
            size_x='fill',
            size_y='auto',
        ))

        self._result_popup = StyledPopup(
            title='popup.win.title' if won else 'popup.boom.title',
            show_close_button=True,
            size_x=dp(420),
            size_y='auto',
            content_widget=body,
            actions=[
                {'text': 'popup.btn.inspect', 'style': 'text-button'},
                {
                    'text': 'popup.btn.play_again',
                    'style': 'button',
                    'on_release': lambda _p: self._start_new_game(),
                },
            ],
        )
        self._result_popup.open()

    def _show_rules_popup(self) -> None:
        lbl = StyledLabel(
            text='popup.rules.body',
            style='body-medium',
            size_x='fill',
            size_y='auto',
        )
        StyledPopup(
            title='popup.rules.title',
            show_close_button=True,
            size_x=dp(450),
            size_y='auto',
            content_widget=lbl,
            actions=[{'text': 'popup.btn.ok', 'style': 'button'}],
        ).open()

    # ------------------------------------------------------------------ #
    #  Проекция диффа из MinesweeperCore на числовые слои карты
    # ------------------------------------------------------------------ #

    def _sync_cells(self, cells: list[tuple[int, int]]) -> None:
        for r, c in cells:
            token = self.core.get_cell_token(r, c)

            if token == 'mine_exploded':
                bg_id = 2
            elif token in ('closed', 'flag'):
                bg_id = 0
            else:
                bg_id = 1

            icon_id = TOKEN_TO_ICON_ID.get(token, 0)
            self.adapter.set_cell('board', r, c, bg_id)
            self.adapter.set_cell('icons', r, c, icon_id)

    # ------------------------------------------------------------------ #
    #  Физический взрыв за пределами ячейки (PhysicsGameObject)
    # ------------------------------------------------------------------ #

    def _spawn_explosion_effect(self, row: int, col: int) -> None:
        self._boom.play()
        boom = TileGameObject(
            entity_id=f'boom_{row}_{col}',
            kind='explosion',
            is_effect=True,
            row=float(row),
            col=float(col),
            scale=2.6,
            assets={'boom': 'explosion'},
            initial_state='boom',
        )
        self.adapter.add_object(boom, layer='vfx')


if __name__ == '__main__':
    MinesweeperApp().run()
