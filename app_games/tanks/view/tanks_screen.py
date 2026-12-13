from __future__ import annotations

from typing import Any

from kivy.core.window import Window
from kivy.metrics import dp

from ui_kit import StyledBoxLayout, StyledButton, StyledLabel, Theme, UI
from ui_kit.dialogs.styled_popup import StyledPopup
from ui_kit.game.tilemap.tilemap_view import TileMapView
from ui_kit.widgets.styled_dropdown import StyledDropdown
from ui_kit.widgets.styled_timer import StyledSegmentDisplay
from ui_kit.widgets.styled_tool_bar import StyledToolBar
from ui_kit.dialogs.theme_picker_dialog import ThemePickerDialog
from app_games.tanks.viewmodel.tanks_vm import TanksViewModel
from input_kit.state import InputState

class TanksScreen(StyledBoxLayout):
    """Экран «Танчиков»: плавное движение (удержание клавиш / виртуальный стик) и стрельба."""

    def __init__(self, vm: TanksViewModel, **kwargs: Any):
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
        self._dir_stack: list[str] = []
        self._touch_start: tuple[float, float] | None = None
        self._active_stick_id: int | None = None

        self._build_toolbar()
        self._build_hud()
        self._build_board_area()
        self._bind_viewmodel()
        

    def _build_toolbar(self):
        top_bar = StyledToolBar(height=dp(48), tool_action=self._on_toolbar_action)

        top_bar.add_tool(
            'tanks.toolbar.rules',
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
            'tanks.toolbar.theme',
            icon='palette',
            tool_id='pick_color',
            style='outlined-button',
        )
        self.add_widget(top_bar)

    def _build_hud(self):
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

        self.score_display = StyledSegmentDisplay(
            display_text=self.vm.score_text,
            render_mode='led_red',
            size_x=dp(120),
            size_y=dp(48),
        )
        hud.add_widget(self.score_display)

        hud.add_widget(StyledBoxLayout(size_x='fill', size_y=1))

        self.face_btn = StyledButton(
            text='',
            icon=self.vm.face_icon,
            icon_size='28dp',
            icon_gravity='center',
            style='tonal-button',
            size_x=dp(52),
            size_y=dp(48),
            on_release=lambda *_: self.vm.restart_game(),
        )
        hud.add_widget(self.face_btn)

        hud.add_widget(StyledBoxLayout(size_x='fill', size_y=1))

        self.enemies_display = StyledSegmentDisplay(
            display_text=self.vm.enemies_text,
            render_mode='led_red',
            size_x=dp(110),
            size_y=dp(48),
        )
        hud.add_widget(self.enemies_display)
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

    def _build_board_area(self):
        self.game_map = TileMapView(
            world=self.vm.world,
            cell_size=36.0,
            #spacing=1.0,
            background_color=self.vm.current_bg_color,
            background_shader = 'cloud_shadows',
            selection_mode='none',
            box_select_button='none',
            pan_button='none',
            camera_follow_selection=False,
            auto_fit=True,
            auto_tick=True,
            input_handler=lambda _dt, state: self._process_input(state),
            viewer_team=None,
            size_x='fill',
            size_y='fill',
            show_grid=False,
           
        )
        self.add_widget(self.game_map)

    def _bind_viewmodel(self):
        self.vm.bind(
            score_text=lambda _vm, val: setattr(self.score_display, 'display_text', val),
            enemies_text=lambda _vm, val: setattr(self.enemies_display, 'display_text', val),
            display_blinking=self._sync_blinking,
            face_icon=lambda _vm, val: setattr(self.face_btn, 'icon', val),
            status_key=lambda _vm, val: setattr(self.status_lbl, 'text', val),
            status_args=lambda _vm, val: setattr(self.status_lbl, 'tr_args', dict(val)),
            on_dialog=self._on_vm_dialog,
            on_theme_changed=self._on_vm_theme_changed,
        )

    def _sync_blinking(self, _vm: Any, blinking: bool):
        self.score_display.blinking = blinking
        self.enemies_display.blinking = blinking

    def _on_toolbar_action(self, tool_id: str):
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
    ):
        UI.apply_theme(Theme(seed=seed, mode=mode))
        self.game_map.background_color = bg_color


    # ------------------------------------------------------------------ #
    #  Управление через Engine.inputs: стек направлений + виртуальный стик
    # ------------------------------------------------------------------ #

    def _process_input(self, state: InputState) -> None:
        if any(isinstance(w, StyledPopup) for w in Window.children):
            if self._dir_stack:
                self._dir_stack.clear()
                self.vm.set_move_direction(None)
            return

        # 1. Клавиатура: обновляем стек направлений (последняя нажатая имеет приоритет)
        dir_keys = (
            ('up', ('up', 'w')),
            ('down', ('down', 's')),
            ('left', ('left', 'a')),
            ('right', ('right', 'd')),
        )
        stack_changed = False
        for direction, keys in dir_keys:
            if any(state.is_key_just_pressed(k) for k in keys):
                if direction not in self._dir_stack:
                    self._dir_stack.append(direction)
                    stack_changed = True
            if any(state.is_key_just_released(k) for k in keys):
                if not any(state.is_key_down(k) for k in keys) and direction in self._dir_stack:
                    self._dir_stack.remove(direction)
                    stack_changed = True

        if stack_changed:
            self.vm.set_move_direction(self._dir_stack[-1] if self._dir_stack else None)

        # Выстрел по пробелу
        if state.is_key_just_pressed('space'):
            self.vm.fire()

        # 2. Виртуальный стик (перетаскивание) и выстрел по короткому тапу
        for ptr in state.pointers.values():
            if ptr.button != 0:
                continue

            if ptr.just_pressed:
                kivy_y = Window.height - ptr.y
                if self.game_map.collide_point(ptr.x, kivy_y):
                    self._touch_start = (ptr.x, ptr.y)
                continue

            if self._touch_start is None:
                continue

            dx = ptr.x - self._touch_start[0]
            dy = ptr.y - self._touch_start[1]
            moved = max(abs(dx), abs(dy)) >= dp(16)

            if ptr.just_released:
                if not moved:
                    self.vm.fire()
                self._touch_start = None
                if not self._dir_stack:
                    self.vm.set_move_direction(None)
            elif moved:
                if abs(dx) > abs(dy):
                    self.vm.set_move_direction('right' if dx >= 0 else 'left')
                else:
                    # В InputState ось Y направлена вниз, поэтому dy < 0 — вверх
                    self.vm.set_move_direction('up' if dy < 0 else 'down')
            break

    def _on_vm_dialog(self, _vm: Any, kind: str, payload: dict[str, Any]):
        if kind == 'result':
            self._show_result_popup(payload)

    def _show_result_popup(self, data: dict[str, Any]):
        StyledPopup(
            title='tanks.popup.win.title' if data['won'] else 'tanks.popup.over.title',
            show_close_button=True,
            size_x=dp(400),
            size_y='auto',
            content_widget=StyledLabel(
                text='tanks.popup.result.score',
                tr_args={'score': data['score']},
                style='body-medium',
                size_x='fill',
                size_y='auto',
            ),
            actions=[
                {'text': 'tanks.popup.btn.close', 'style': 'text-button'},
                {
                    'text': 'tanks.popup.btn.play_again',
                    'style': 'button',
                    'on_release': lambda _p: self.vm.restart_game(),
                },
            ],
        ).open()

    def _show_rules_popup(self):
        StyledPopup(
            title='tanks.popup.rules.title',
            show_close_button=True,
            size_x=dp(450),
            size_y='auto',
            content_widget=StyledLabel(
                text='tanks.popup.rules.body',
                style='body-medium',
                size_x='fill',
                size_y='auto',
            ),
            actions=[{'text': 'tanks.popup.btn.ok', 'style': 'button'}],
        ).open()
