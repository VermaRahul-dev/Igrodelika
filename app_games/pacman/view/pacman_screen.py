from __future__ import annotations

from typing import Any

from kivy.core.window import Window
from kivy.metrics import dp

from ui_kit import StyledBoxLayout, StyledIcon, StyledLabel
from ui_kit.dialogs.styled_popup import StyledPopup
from ui_kit.game.tilemap.tilemap_view import TileMapView
from ui_kit.widgets.styled_dropdown import StyledDropdown
from ui_kit.widgets.styled_timer import StyledSegmentDisplay
from ui_kit.widgets.styled_tool_bar import StyledToolBar
from app_games.pacman.viewmodel.pacman_vm import PacmanViewModel
from input_kit.state import InputState

class PacmanScreen(StyledBoxLayout):
    """Экран Pac-Man: только вёрстка виджетов, ввод и подписка на свойства ViewModel."""

    def __init__(self, vm: PacmanViewModel, **kwargs: Any) -> None:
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
        self._heart_icons: list[StyledIcon] = []
        self._last_direction: str = None

        self._build_toolbar()
        self._build_hud()
        self._build_board_area()
        self._bind_viewmodel()
       

    # ------------------------------------------------------------------ #
    #  Построение виджетов
    # ------------------------------------------------------------------ #

    def _build_toolbar(self) -> None:
        top_bar = StyledToolBar(height=dp(48), tool_action=self._on_toolbar_action)

        top_bar.add_tool(
            'pacman.toolbar.restart',
            icon='restart',
            tool_id='restart',
            style='tonal-button',
        )
        top_bar.add_tool(
            'pacman.toolbar.rules',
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
            value=self.vm.lang,
            items=[
                {'text': 'RU', 'value': 'ru'},
                {'text': 'EN', 'value': 'en'},
            ],
            on_select=lambda _dd, val, *_a: self.vm.set_language(val),
        )
        top_bar.add_widget(self.lang_dropdown)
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

        self.score_display = StyledSegmentDisplay(
            display_text=self.vm.score_text,
            render_mode='led_red',
            size_x=dp(120),
            size_y=dp(48),
        )
        hud.add_widget(self.score_display)

        hud.add_widget(StyledBoxLayout(size_x='fill', size_y=1))

        # Индикатор жизней (3 иконки сердечек)
        lives_box = StyledBoxLayout(
            orientation='horizontal',
            align_items='center',
            style='',
            spacing='4dp',
            size_x='auto',
            size_y='auto',
        )
        for _ in range(3):
            heart = StyledIcon(
                source='mdi:heart',
                icon_color=(0.95, 0.25, 0.30, 1.0),
                icon_size=dp(26),
            )
            self._heart_icons.append(heart)
            lives_box.add_widget(heart)
        hud.add_widget(lives_box)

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
        shader = self.vm.world.metadata.get('background_shader', 'crt_scanlines')
        self.game_map = TileMapView(
            world=self.vm.world,
            cell_size=36.0,
            spacing=0.0,
            # min_zoom=1.0,
            # max_zoom=1.0,
            # zoom_step=0.0,
            background_color=self.vm.background_color,
            background_shader = shader,
            selection_mode='none',
            box_select_button='none',
            pan_button='middle',
            camera_follow_selection=False,
            auto_fit=True,
            auto_tick=True,
            input_handler=lambda _dt, state: self._process_input(state),
            viewer_team=None,
            size_x='fill',
            size_y='fill',
        )
        self.add_widget(self.game_map)

    # ------------------------------------------------------------------ #
    #  Реактивный биндинг ViewModel -> Виджеты
    # ------------------------------------------------------------------ #

    def _bind_viewmodel(self) -> None:
        self.vm.bind(
            score_text=lambda _vm, val: setattr(self.score_display, 'display_text', val),
            lives_count=self._sync_hearts,
            status_key=lambda _vm, val: setattr(self.status_lbl, 'text', val),
            status_args=lambda _vm, val: setattr(self.status_lbl, 'tr_args', dict(val)),
            on_dialog=self._on_vm_dialog,
        )
        self._sync_hearts(self.vm, self.vm.lives_count)

    def _sync_hearts(self, _vm: Any, lives: int) -> None:
        for idx, heart in enumerate(self._heart_icons):
            alive = idx < int(lives)
            heart.asset = 'mdi:heart' if alive else 'mdi:heart-outline'
            heart.icon_color = (0.95, 0.25, 0.30, 1.0) if alive else (0.45, 0.48, 0.55, 0.5)

    def _on_toolbar_action(self, tool_id: str) -> None:
        if tool_id == 'restart':
            self.vm.restart_game()
        elif tool_id == 'rules':
            self._show_rules_popup()

    # ------------------------------------------------------------------ #
    #  Управление через Engine.inputs: клавиатура (стрелки / WASD) и свайпы
    # ------------------------------------------------------------------ #

    def _process_input(self, state: InputState) -> None:
        if any(isinstance(w, StyledPopup) for w in Window.children):
            return

        # 1. Клавиатура (работает на любой раскладке благодаря scancode в бэкенде)
        if state.is_key_just_pressed('up') or state.is_key_just_pressed('w'):
            self.vm.set_direction('up')
        elif state.is_key_just_pressed('down') or state.is_key_just_pressed('s'):
            self.vm.set_direction('down')
        elif state.is_key_just_pressed('left') or state.is_key_just_pressed('a'):
            self.vm.set_direction('left')
        elif state.is_key_just_pressed('right') or state.is_key_just_pressed('d'):
            self.vm.set_direction('right')

        # 2. Свайпы по игровому полю (пробрасываются через BaseMapView)
        for ptr in state.pointers.values():
            if ptr.button != 0:
                continue

            if ptr.just_released:
                self._touch_start = None
                continue

            if ptr.just_pressed or self._touch_start is None:
                kivy_y = Window.height - ptr.y
                if self.game_map.collide_point(ptr.x, kivy_y):
                    self._touch_start = (ptr.x, ptr.y)
                continue

            dx = ptr.x - self._touch_start[0]
            dy = ptr.y - self._touch_start[1]

            if max(abs(dx), abs(dy)) >= dp(18):
                if abs(dx) > abs(dy):
                    self.vm.set_direction('right' if dx > 0 else 'left')
                else:
                    # В InputState ось Y направлена вниз, поэтому dy < 0 — это свайп вверх
                    self.vm.set_direction('up' if dy < 0 else 'down')
                self._touch_start = (ptr.x, ptr.y)
            break


    # ------------------------------------------------------------------ #
    #  Модальные окна
    # ------------------------------------------------------------------ #

    def _on_vm_dialog(self, _vm: Any, kind: str, payload: dict[str, Any]) -> None:
        if kind == 'result':
            self._show_result_popup(payload)

    def _show_result_popup(self, data: dict[str, Any]) -> None:
        StyledPopup(
            title='pacman.popup.win.title' if data['won'] else 'pacman.popup.over.title',
            show_close_button=True,
            size_x=dp(400),
            size_y='auto',
            content_widget=StyledLabel(
                text='pacman.popup.result.score',
                tr_args={'score': data['score']},
                style='body-medium',
                size_x='fill',
                size_y='auto',
            ),
            actions=[
                {'text': 'pacman.popup.btn.close', 'style': 'text-button'},
                {
                    'text': 'pacman.popup.btn.play_again',
                    'style': 'button',
                    'on_release': lambda _p: self.vm.restart_game(),
                },
            ],
        ).open()

    def _show_rules_popup(self) -> None:
        StyledPopup(
            title='pacman.popup.rules.title',
            show_close_button=True,
            size_x=dp(440),
            size_y='auto',
            content_widget=StyledLabel(
                text='pacman.popup.rules.body',
                style='body-medium',
                size_x='fill',
                size_y='auto',
            ),
            actions=[{'text': 'pacman.popup.btn.ok', 'style': 'button'}],
        ).open()
