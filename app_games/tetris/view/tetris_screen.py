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
from app_games.tetris.viewmodel.tetris_vm import TetrisViewModel
from input_kit.state import InputState

class TetrisScreen(StyledBoxLayout):
    """Экран Тетриса: вёрстка, управление (клавиатура + тап/свайп) и подписка на ViewModel."""

    def __init__(self, vm: TetrisViewModel, **kwargs: Any) -> None:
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
        self._touch_start: tuple[float, float] | None = None
        self._touch_moved: bool = False
        self._repeat_timers: dict[str, float] = {}
        self._build_toolbar()
        self._build_hud()
        self._build_board_area()
        self._bind_viewmodel()
       

    def _build_toolbar(self) -> None:
        top_bar = StyledToolBar(height=dp(48), tool_action=self._on_toolbar_action)

        top_bar.add_tool(
            'tetris.toolbar.rules',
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
            'tetris.toolbar.theme',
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

        # Слева — счёт
        self.score_display = StyledSegmentDisplay(
            display_text=self.vm.score_text,
            render_mode='led_red',
            size_x='156dp',
            size_y='48dp',
        )
        hud.add_widget(self.score_display)

        hud.add_widget(StyledBoxLayout(size_x='fill', size_y=1))

        # По центру — смайлик рестарта
        self.face_btn = StyledButton(
            text='',
            icon=self.vm.face_icon,
            icon_size='28dp',
            icon_gravity='center',
            style='tonal-button',
            size_x=dp(96),
            size_y=dp(48),
            on_release=lambda *_: self.vm.restart_game(),
        )
        hud.add_widget(self.face_btn)

        hud.add_widget(StyledBoxLayout(size_x='fill', size_y=1))

        # Справа — количество собранных линий
        self.lines_display = StyledSegmentDisplay(
            display_text=self.vm.lines_text,
            render_mode='led_red',
            size_x=dp(156),
            size_y=dp(48),
        )
        hud.add_widget(self.lines_display)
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
        self.game_map = TileMapView(
            world=self.vm.world,
            cell_size=34.0,
            spacing=0.0,
            show_grid=True,
            grid_color=self._grid_color_for_mode(self.vm.mode),
            background_color=self.vm.current_bg_color,
            background_shader='night_city',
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
            lines_text=lambda _vm, val: setattr(self.lines_display, 'display_text', val),
            display_blinking=self._sync_blinking,
            face_icon=lambda _vm, val: setattr(self.face_btn, 'icon', val),
            status_key=lambda _vm, val: setattr(self.status_lbl, 'text', val),
            status_args=lambda _vm, val: setattr(self.status_lbl, 'tr_args', dict(val)),
            on_dialog=self._on_vm_dialog,
            on_theme_changed=self._on_vm_theme_changed,
        )

    def _sync_blinking(self, _vm: Any, blinking: bool) -> None:
        self.score_display.blinking = blinking
        self.lines_display.blinking = blinking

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
        self.game_map.grid_color = self._grid_color_for_mode(mode)

    @staticmethod
    def _grid_color_for_mode(mode: str) -> tuple[float, float, float, float]:
        # В тёмной теме — чёткие светло-серые линии; в светлой — контрастные графитовые
        return (1.0, 1.0, 1.0, 0.22) if mode == 'dark' else (0.12, 0.14, 0.20, 0.28)


    # ------------------------------------------------------------------ #
    #  Управление через Engine.inputs: клавиатура (с автоповтором) + тап/свайп
    # ------------------------------------------------------------------ #

    def _check_repeatable(
        self,
        dt: float,
        state: InputState,
        action: str,
        keys: tuple[str, ...],
        initial_delay: float = 0.16,
        repeat_interval: float = 0.045,
    ) -> bool:
        if any(state.is_key_just_pressed(k) for k in keys):
            self._repeat_timers[action] = initial_delay
            return True
        if any(state.is_key_down(k) for k in keys):
            rem = self._repeat_timers.get(action, initial_delay) - dt
            if rem <= 0.0:
                self._repeat_timers[action] = repeat_interval
                return True
            self._repeat_timers[action] = rem
        else:
            self._repeat_timers.pop(action, None)
        return False

    def _process_input(self, dt: float, state: InputState) -> None:
        if any(isinstance(w, StyledPopup) for w in Window.children):
            self._repeat_timers.clear()
            return

        # 1. Клавиатура: одиночные нажатия (поворот и Hard Drop)
        if state.is_key_just_pressed('up') or state.is_key_just_pressed('w'):
            self.vm.rotate()
        if state.is_key_just_pressed('space'):
            self.vm.hard_drop()

        # Удерживаемые клавиши с мягким автоповтором (DAS/ARR)
        if self._check_repeatable(dt, state, 'left', ('left', 'a')):
            self.vm.move_left()
        if self._check_repeatable(dt, state, 'right', ('right', 'd')):
            self.vm.move_right()
        if self._check_repeatable(dt, state, 'down', ('down', 's'), initial_delay=0.08, repeat_interval=0.04):
            self.vm.soft_drop()

        # 2. Тач / мышь: свайпы по клеткам, быстрый свайп вниз и поворот по короткому тапу
        step_px = dp(24)
        for ptr in state.pointers.values():
            if ptr.button != 0:
                continue

            if ptr.just_pressed:
                kivy_y = Window.height - ptr.y
                if self.game_map.collide_point(ptr.x, kivy_y):
                    self._touch_start = (ptr.x, ptr.y)
                    self._touch_moved = False
                continue

            if self._touch_start is None:
                continue

            if ptr.just_released:
                if not self._touch_moved:
                    self.vm.rotate()
                self._touch_start = None
                self._touch_moved = False
                continue

            dx = ptr.x - self._touch_start[0]
            dy = ptr.y - self._touch_start[1]

            if abs(dx) >= step_px:
                self._touch_moved = True
                if dx > 0:
                    self.vm.move_right()
                else:
                    self.vm.move_left()
                self._touch_start = (ptr.x, self._touch_start[1])
            # В InputState ось Y растет вниз, поэтому свайп вниз — это dy >= step_px
            elif dy >= step_px:
                self._touch_moved = True
                self.vm.soft_drop()
                self._touch_start = (self._touch_start[0], ptr.y)
            break

    # ------------------------------------------------------------------ #
    #  Модальные окна
    # ------------------------------------------------------------------ #

    def _on_vm_dialog(self, _vm: Any, kind: str, payload: dict[str, Any]) -> None:
        if kind == 'result':
            self._show_result_popup(payload)

    def _show_result_popup(self, data: dict[str, Any]) -> None:
        StyledPopup(
            title='tetris.popup.over.title',
            show_close_button=True,
            size_x=dp(400),
            size_y='auto',
            content_widget=StyledLabel(
                text='tetris.popup.result.score',
                tr_args={'score': data['score'], 'lines': data['lines']},
                style='body-medium',
                size_x='fill',
                size_y='auto',
            ),
            actions=[
                {'text': 'tetris.popup.btn.close', 'style': 'text-button'},
                {
                    'text': 'tetris.popup.btn.play_again',
                    'style': 'button',
                    'on_release': lambda _p: self.vm.restart_game(),
                },
            ],
        ).open()

    def _show_rules_popup(self) -> None:
        StyledPopup(
            title='tetris.popup.rules.title',
            show_close_button=True,
            size_x=dp(440),
            size_y='auto',
            content_widget=StyledLabel(
                text='tetris.popup.rules.body',
                style='body-medium',
                size_x='fill',
                size_y='auto',
            ),
            actions=[{'text': 'tetris.popup.btn.ok', 'style': 'button'}],
        ).open()
