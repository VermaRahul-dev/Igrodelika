from __future__ import annotations

from typing import Any

from kivy.core.window import Window
from kivy.metrics import dp

from input_kit.state import InputState
from ui_kit import StyledBoxLayout, StyledButton, StyledLabel, Theme, UI
from ui_kit.dialogs.styled_popup import StyledPopup
from ui_kit.dialogs.theme_picker_dialog import ThemePickerDialog
from ui_kit.game.tilemap.tilemap_view import TileMapView
from ui_kit.widgets.styled_dropdown import StyledDropdown
from ui_kit.widgets.styled_timer import StyledSegmentDisplay
from ui_kit.widgets.styled_tool_bar import StyledToolBar
from app_games.bomberman.viewmodel.bomberman_vm import BombermanViewModel


class BombermanScreen(StyledBoxLayout):
    """Экран Бомбермена: управление через InputState (стрелки/WASD + Space или свайпы/тап)."""

    def __init__(self, vm: BombermanViewModel, **kwargs: Any) -> None:
        super().__init__(
            orientation='vertical',
            style='',
            size_x='fill',
            size_y='fill',
            padding='10dp',
            spacing='8dp',
            **kwargs,
        )
        self.vm = vm
        self._move_cd: float = 0.0
        self._pointer_start: tuple[float, float] | None = None
        self._build_toolbar()
        self._build_hud()
        self._build_board_area()
        self._bind_viewmodel()

    def _build_toolbar(self) -> None:
        top_bar = StyledToolBar(height=dp(48), tool_action=self._on_toolbar_action)
        top_bar.add_tool(
            'bomberman.toolbar.rules',
            icon='help-circle-outline',
            tool_id='rules',
            style='text-button',
        )
        top_bar.add_divider()

        self.lang_dropdown = StyledDropdown(
            trailing_icon='chevron-down',
            style='outlined-button',
            auto_translate=False,
            size_hint=(None, None),
            width=dp(88),
            height=dp(38),
            auto_size=False,
            menu_width_mode='field',
            value=self.vm.lang,
            items=[
                {'text': 'RU', 'value': 'ru'},
                {'text': 'EN', 'value': 'en'},
            ],
            on_select=lambda _dd, val, *_a: self.vm.set_language(val),
        )
        top_bar.add_widget(self.lang_dropdown)

        top_bar.add_tool(
            'bomberman.toolbar.theme',
            icon='palette',
            tool_id='pick_color',
            style='outlined-button',
        )
        self.add_widget(top_bar)

    def _build_hud(self) -> None:
        hud = StyledBoxLayout(
            orientation='horizontal',
            align_items='center',
            style='surface-container',
            border_radius='12dp',
            padding=('14dp', '8dp'),
            spacing='12dp',
            size_x='fill',
            size_y=dp(84),
        )

        # 1. Блок Счёта (style='' — прозрачный контейнер)
        score_box = StyledBoxLayout(
            orientation='vertical',
            align_items='center',
            style='',
            spacing='2dp',
            size_x='auto',
            size_y='auto',
        )
        score_box.add_widget(
            StyledLabel(
                text='SCORE',
                auto_translate=False,
                style='label-small',
                halign='center',
                size_x='auto',
                size_y='auto',
            )
        )
        self.score_display = StyledSegmentDisplay(
            display_text=self.vm.score_text,
            render_mode='led_red',
            size_x=dp(132),
            size_y=dp(42),
        )
        score_box.add_widget(self.score_display)
        hud.add_widget(score_box)

        hud.add_widget(StyledBoxLayout(style='', size_x='fill', size_y=dp(1)))

        # 2. Центральный блок: Уровень + Смайлик + Чипы арсенала
        center_box = StyledBoxLayout(
            orientation='vertical',
            align_items='center',
            style='',
            spacing='4dp',
            size_x='auto',
            size_y='auto',
        )

        top_row = StyledBoxLayout(
            orientation='horizontal',
            align_items='center',
            style='',
            spacing='8dp',
            size_x='auto',
            size_y='auto',
        )
        self.level_chip = StyledButton(
            text=f'LVL {self.vm.level_num}',
            auto_translate=False,
            icon='stairs-up',
            icon_size='16dp',
            style='tonal-button',
            size_x=dp(84),
            size_y=dp(36),
        )
        top_row.add_widget(self.level_chip)

        self.face_btn = StyledButton(
            text='',
            icon=self.vm.face_icon,
            icon_size='26dp',
            icon_gravity='center',
            style='button',
            size_x=dp(44),
            size_y=dp(38),
            on_release=lambda *_: self.vm.restart_game(),
        )
        top_row.add_widget(self.face_btn)

        self.bomb_chip = StyledButton(
            text=f'×{self.vm.bombs_num}',
            auto_translate=False,
            icon='bomb',
            icon_size='16dp',
            style='outlined-button',
            size_x=dp(68),
            size_y=dp(36),
        )
        top_row.add_widget(self.bomb_chip)

        self.range_chip = StyledButton(
            text=f'×{self.vm.range_num}',
            auto_translate=False,
            icon='fire',
            icon_size='16dp',
            style='outlined-button',
            size_x=dp(68),
            size_y=dp(36),
        )
        top_row.add_widget(self.range_chip)
        center_box.add_widget(top_row)

        self.status_lbl = StyledLabel(
            text=self.vm.status_key,
            tr_args=dict(self.vm.status_args),
            style='label-small',
            halign='center',
            size_x='auto',
            size_y='auto',
        )
        center_box.add_widget(self.status_lbl)
        hud.add_widget(center_box)

        hud.add_widget(StyledBoxLayout(style='', size_x='fill', size_y=dp(1)))

        # 3. Блок Врагов
        enemies_box = StyledBoxLayout(
            orientation='vertical',
            align_items='center',
            style='',
            spacing='2dp',
            size_x='auto',
            size_y='auto',
        )
        enemies_box.add_widget(
            StyledLabel(
                text='ENEMIES',
                auto_translate=False,
                style='label-small',
                halign='center',
                size_x='auto',
                size_y='auto',
            )
        )
        self.enemies_display = StyledSegmentDisplay(
            display_text=self.vm.enemies_text,
            render_mode='led_red',
            size_x=dp(96),
            size_y=dp(42),
        )
        enemies_box.add_widget(self.enemies_display)
        hud.add_widget(enemies_box)

        self.add_widget(hud)



    def _build_board_area(self) -> None:
        self.game_map = TileMapView(
            world=self.vm.world,
            cell_size=38.0,
            spacing=0.0,
            background_color=self.vm.current_bg_color,
            background_shader='dungeon_embers',
            selection_mode='none',
            box_select_button='none',
            pan_button='none',
            camera_follow_selection=False,
            auto_fit=True,
            auto_tick=True,
            input_handler=self._process_input,
            viewer_team=None,
            size_x='fill',
            size_y='fill',
        )
        self.add_widget(self.game_map)

    def _bind_viewmodel(self) -> None:
        self.vm.bind(
            score_text=lambda _vm, val: setattr(self.score_display, 'display_text', val),
            enemies_text=lambda _vm, val: setattr(self.enemies_display, 'display_text', val),
            display_blinking=self._sync_blinking,
            face_icon=lambda _vm, val: setattr(self.face_btn, 'icon', val),
            status_key=lambda _vm, val: setattr(self.status_lbl, 'text', val),
            status_args=lambda _vm, val: setattr(self.status_lbl, 'tr_args', dict(val)),
            on_dialog=self._on_vm_dialog,
            on_theme_changed=self._on_vm_theme_changed,
            level_num=lambda _vm, val: setattr(self.level_chip, 'text', f'LVL {val}'),
            bombs_num=lambda _vm, val: setattr(self.bomb_chip, 'text', f'×{val}'),
            range_num=lambda _vm, val: setattr(self.range_chip, 'text', f'×{val}'),
        )

    def _sync_blinking(self, _vm: Any, blinking: bool) -> None:
        self.score_display.blinking = blinking
        self.enemies_display.blinking = blinking

    def _on_toolbar_action(self, tool_id: str) -> None:
        if tool_id == 'pick_color':
            ThemePickerDialog.show(self.vm.seed, self.vm.mode, self.vm.apply_theme)
        elif tool_id == 'rules':
            self._show_rules_popup()

    def _on_vm_theme_changed(
        self,
        _vm: Any,
        seed: str,
        mode: str,
        bg_color: tuple[float, ...],
    ) -> None:
        UI.apply_theme(Theme(seed=seed, mode=mode))
        self.game_map.background_color = bg_color

    def _on_vm_dialog(self, _vm: Any, kind: str, payload: dict[str, Any]) -> None:
        if kind == 'result':
            self._show_result_popup(payload)

    def _show_result_popup(self, data: dict[str, Any]) -> None:
        StyledPopup(
            title='bomberman.popup.win.title' if data['won'] else 'bomberman.popup.over.title',
            show_close_button=True,
            size_x=dp(400),
            size_y='auto',
            content_widget=StyledLabel(
                text='bomberman.popup.result.score',
                tr_args={'score': data['score']},
                style='body-medium',
                size_x='fill',
                size_y='auto',
            ),
            actions=[
                {'text': 'bomberman.popup.btn.close', 'style': 'text-button'},
                {
                    'text': 'bomberman.popup.btn.play_again',
                    'style': 'button',
                    'on_release': lambda _p: self.vm.restart_game(),
                },
            ],
        ).open()

    def _process_input(self, dt: float, state: InputState) -> None:
        if any(isinstance(w, StyledPopup) for w in Window.children):
            return

        if state.is_key_just_pressed('space') or state.is_key_just_pressed('enter'):
            self.vm.place_bomb()

        # Мгновенный шаг при первом нажатии клавиши
        just_dr, just_dc = 0, 0
        if state.is_key_just_pressed('up') or state.is_key_just_pressed('w'):
            just_dr = -1
        elif state.is_key_just_pressed('down') or state.is_key_down('s') and state.is_key_just_pressed('s'):
            just_dr = 1
        elif state.is_key_just_pressed('left') or state.is_key_just_pressed('a'):
            just_dc = -1
        elif state.is_key_just_pressed('right') or state.is_key_just_pressed('d'):
            just_dc = 1

        if just_dr != 0 or just_dc != 0:
            self.vm.move(just_dr, just_dc)
            self._move_cd = 0.16
            return

        # Плавное продолжение шага при удержании клавиши
        self._move_cd = max(0.0, self._move_cd - dt)
        if self._move_cd > 0.0:
            return

        dr, dc = 0, 0
        if state.is_key_down('up') or state.is_key_down('w'):
            dr = -1
        elif state.is_key_down('down') or state.is_key_down('s'):
            dr = 1
        elif state.is_key_down('left') or state.is_key_down('a'):
            dc = -1
        elif state.is_key_down('right') or state.is_key_down('d'):
            dc = 1

        if dr != 0 or dc != 0:
            self.vm.move(dr, dc)
            self._move_cd = 0.14


    def _show_rules_popup(self) -> None:
        StyledPopup(
            title='bomberman.popup.rules.title',
            show_close_button=True,
            size_x=dp(440),
            size_y='auto',
            content_widget=StyledLabel(
                text='bomberman.popup.rules.body',
                style='body-medium',
                size_x='fill',
                size_y='auto',
            ),
            actions=[{'text': 'bomberman.popup.btn.ok', 'style': 'button'}],
        ).open()