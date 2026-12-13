from __future__ import annotations

from typing import Any

from kivy.metrics import dp

from ui_kit import StyledBoxLayout, StyledButton, StyledLabel, Theme, UI
from ui_kit.dialogs.styled_popup import StyledConfirmDialog, StyledPopup
from ui_kit.game.tilemap.tilemap_view import TileMapView
from ui_kit.widgets.styled_dropdown import StyledDropdown
from ui_kit.widgets.styled_timer import StyledSegmentDisplay
from ui_kit.widgets.styled_tool_bar import StyledToolBar
from view.theme_picker_dialog import ThemePickerDialog
from viewmodel.minesweeper_vm import MinesweeperViewModel
from input_kit.state import InputState
from kivy.core.window import Window



class MinesweeperScreen(StyledBoxLayout):
    """Экран Сапёра: только вёрстка виджетов и подписка на свойства ViewModel."""

    def __init__(self, vm: MinesweeperViewModel, **kwargs: Any) -> None:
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

        self._build_toolbar()
        self._build_hud()
        self._build_board_area()
        self._bind_viewmodel()

    # ------------------------------------------------------------------ #
    #  Построение виджетов
    # ------------------------------------------------------------------ #

    def _build_toolbar(self) -> None:
        top_bar = StyledToolBar(height=dp(52), tool_action=self._on_toolbar_action)

        self.size_dropdown = StyledDropdown(
            hint_text='toolbar.size_hint',
            trailing_icon='chevron-down',
            style='outlined-dropdown',
            color='primary',
            size_hint=(None, None),
            width=dp(245),
            height=dp(38),
            auto_size=False,
            menu_width_mode='field',
            value=self.vm.preset_key,
            items=[
                {'kind': 'section', 'text': 'size.section'},
                *[
                    {'text': label_key, 'value': key}
                    for key, label_key in self.vm.presets.items()
                ],
            ],
            on_select=self._on_size_dropdown_select,
        )
        top_bar.add_widget(self.size_dropdown)

        top_bar.add_tool(
            'toolbar.rules',
            icon='help-circle-outline',
            tool_id='rules',
            style='text-button',
        )
        top_bar.add_divider()

        self.lang_dropdown = StyledDropdown(
            trailing_icon='chevron-down',
            style='outlined-dropdown',
            color='primary',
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
            'toolbar.theme',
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
            border_radius='10dp',
            padding=('14dp', '8dp'),
            spacing='12dp',
            size_x='fill',
            size_y='auto',
        )

        self.mines_display = StyledSegmentDisplay(
            display_text=self.vm.mines_text,
            render_mode='led_red',
            size_x=dp(110),
            size_y=dp(48),
        )
        hud.add_widget(self.mines_display)

        hud.add_widget(StyledBoxLayout(size_x='fill', size_y=1))

        self.face_btn = StyledButton(
            text='',
            icon=self.vm.face_icon,
            icon_size='28dp',
            icon_gravity='center',
            style='tonal-button',
            size_x=dp(52),
            size_y=dp(48),
            on_release=lambda *_: self.vm.request_restart(),
        )
        hud.add_widget(self.face_btn)

        hud.add_widget(StyledBoxLayout(size_x='fill', size_y=1))

        self.timer_display = StyledSegmentDisplay(
            display_text=self.vm.timer_text,
            render_mode='led_red',
            size_x=dp(110),
            size_y=dp(48),
        )
        hud.add_widget(self.timer_display)
        self.add_widget(hud)

        self.status_lbl = StyledLabel(
            text=self.vm.status_key,
            tr_args=dict(self.vm.status_args),
            style='body-medium',
            halign='center',
            size_x='fill',
            size_y='auto',
        )
        self.add_widget(self.status_lbl)

    def _build_board_area(self) -> None:
        shader = (
            self.vm.world.metadata.get('background_shader', 'radar_grid')
            if self.vm.world is not None
            else 'radar_grid'
        )
        self.game_map = TileMapView(
            world=self.vm.world,
            cell_size=40.0,
            spacing=2.0,
            background_color=self.vm.current_bg_color,
            background_shader=shader,
            selection_mode='none',
            box_select_button='none',
            pan_button='middle',
            camera_follow_selection=False,
            auto_fit=True,
            auto_tick=True,
            input_handler=lambda _dt, state: self._process_input(state),
            viewer_team=None,
            cell_tap=lambda _v, r, c: self.vm.reveal_cell(r, c),
            cell_right_click=lambda _v, r, c: self.vm.toggle_flag(r, c),
            size_x='fill',
            size_y='fill',
        )
        self.add_widget(self.game_map)


    # ------------------------------------------------------------------ #
    #  Реактивный биндинг ViewModel -> Виджеты
    # ------------------------------------------------------------------ #

    def _bind_viewmodel(self) -> None:
        self.vm.bind(
            mines_text=lambda _vm, val: setattr(self.mines_display, 'display_text', val),
            timer_text=lambda _vm, val: setattr(self.timer_display, 'display_text', val),
            timer_blinking=lambda _vm, val: setattr(self.timer_display, 'blinking', val),
            face_icon=lambda _vm, val: setattr(self.face_btn, 'icon', val),
            status_key=lambda _vm, val: setattr(self.status_lbl, 'text', val),
            status_args=lambda _vm, val: setattr(self.status_lbl, 'tr_args', dict(val)),
            #theme_btn_text=lambda _vm, val: setattr(self.theme_mode_btn, 'text', val),
            preset_key=self._sync_preset_dropdown,
            on_dialog=self._on_vm_dialog,
            on_theme_changed=self._on_vm_theme_changed,
        )

    def _sync_preset_dropdown(self, _vm: Any, key: str) -> None:
        if self.size_dropdown.value != key:
            self.size_dropdown.value = key

    def _on_size_dropdown_select(self, _dd: Any, value: Any, *_args: Any) -> None:
        key = value.get('value') if isinstance(value, dict) else value
        if key:
            self.vm.select_preset(key)

    def _on_toolbar_action(self, tool_id: str) -> None:
        if tool_id == 'toggle_theme':
            self.vm.toggle_theme_mode()
        elif tool_id == 'pick_color':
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

    # ------------------------------------------------------------------ #
    #  Модальные окна
    # ------------------------------------------------------------------ #

    def _on_vm_dialog(self, _vm: Any, kind: str, payload: dict[str, Any]) -> None:
        if kind == 'confirm_size':
            prev_key = payload['prev_key']
            new_key = payload['new_key']
            StyledConfirmDialog.show(
                title='confirm.size.title',
                message='confirm.size.msg',
                confirm_text='confirm.size.yes',
                cancel_text='confirm.size.no',
                on_confirm=lambda: self.vm.apply_preset(new_key),
                on_cancel=lambda: self._sync_preset_dropdown(self.vm, prev_key),
            )
        elif kind == 'confirm_restart':
            StyledConfirmDialog.show(
                title='confirm.restart.title',
                message='confirm.restart.msg',
                confirm_text='confirm.restart.yes',
                cancel_text='confirm.restart.no',
                on_confirm=self.vm.restart_game,
            )
        elif kind == 'result':
            self._show_result_popup(payload)

    def _show_result_popup(self, data: dict[str, Any]) -> None:
        body = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_x='fill',
            size_y='auto',
            spacing=dp(6),
        )
        for text_key, args in [
            ('popup.result.mode', {'mode': data['mode_name']}),
            ('popup.result.time', {'seconds': data['seconds']}),
            (
                'popup.result.progress',
                {'opened': data['opened'], 'total': data['total'], 'pct': data['pct']},
            ),
        ]:
            body.add_widget(StyledLabel(
                text=text_key,
                tr_args=args,
                style='body-medium',
                size_x='fill',
                size_y='auto',
            ))

        StyledPopup(
            title='popup.win.title' if data['won'] else 'popup.boom.title',
            show_close_button=True,
            size_x=dp(420),
            size_y='auto',
            content_widget=body,
            actions=[
                {'text': 'popup.btn.inspect', 'style': 'text-button'},
                {
                    'text': 'popup.btn.play_again',
                    'style': 'button',
                    'on_release': lambda _p: self.vm.restart_game(),
                },
            ],
        ).open()

    def _show_rules_popup(self) -> None:
        StyledPopup(
            title='popup.rules.title',
            show_close_button=True,
            size_x=dp(450),
            size_y='auto',
            content_widget=StyledLabel(
                text='popup.rules.body',
                style='body-medium',
                size_x='fill',
                size_y='auto',
            ),
            actions=[{'text': 'popup.btn.ok', 'style': 'button'}],
        ).open()


    # ------------------------------------------------------------------ #
    #  Единый кадр игры (вызывается из Engine.loop)
    # ------------------------------------------------------------------ 
    def _process_input(self, state: InputState) -> None:
        if any(isinstance(w, StyledPopup) for w in Window.children):
            return

        # Бонус через Engine.inputs: быстрый рестарт по клавише R (или русской К)
        if state.is_key_just_pressed('r'):
            self.vm.request_restart()