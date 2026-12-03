from __future__ import annotations

from typing import Any

from kivy.core.window import Window
from kivy.metrics import dp

from ui import StyledBoxLayout, StyledButton, StyledLabel, Theme, UI
from ui.dialogs.styled_popup import StyledPopup
from ui.game.tilemap.tilemap_view import TileMapView
from ui.widgets.styled_dropdown import StyledDropdown
from ui.widgets.styled_timer import StyledSegmentDisplay
from ui.widgets.styled_tool_bar import StyledToolBar
from ui.dialogs.theme_picker_dialog import ThemePickerDialog
from viewmodel.sokoban_vm import SokobanViewModel


class SokobanScreen(StyledBoxLayout):
    """Экран Сокобана: выбор уровня, кнопка Undo, клавиатура и свайпы."""

    def __init__(self, vm: SokobanViewModel, **kwargs: Any) -> None:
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

        self._build_toolbar()
        self._build_hud()
        self._build_board_area()
        self._bind_viewmodel()
        self._bind_input()

    def _build_toolbar(self) -> None:
        top_bar = StyledToolBar(height=dp(48), tool_action=self._on_toolbar_action)

        # Выбор уровня (легко масштабируется при добавлении новых уровней)
        level_items = [
            {'text': f'Lvl {i + 1}', 'value': i}
            for i in range(self.vm.world.core.level_count)
        ]
        self.level_dropdown = StyledDropdown(
            trailing_icon='chevron-down',
            style='outlined-button',
            auto_translate=False,
            size_hint=(None, None),
            width=dp(105),
            height=dp(38),
            auto_size=False,
            menu_width_mode='field',
            value=int(self.vm.selected_level),
            items=level_items,
            on_select=lambda _dd, val, *_a: self.vm.select_level(int(val)),
        )
        top_bar.add_widget(self.level_dropdown)

        top_bar.add_tool(
            'sokoban.toolbar.undo',
            icon='undo',
            tool_id='undo',
            style='tonal-button',
        )
        top_bar.add_tool(
            'sokoban.toolbar.rules',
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
            'sokoban.toolbar.theme',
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

        # Слева — количество шагов
        self.moves_display = StyledSegmentDisplay(
            display_text=self.vm.moves_text,
            render_mode='led_red',
            size_x=dp(110),
            size_y=dp(48),
        )
        hud.add_widget(self.moves_display)

        hud.add_widget(StyledBoxLayout(size_x='fill', size_y=1))

        # По центру — смайлик сброса уровня
        self.face_btn = StyledButton(
            text='',
            icon=self.vm.face_icon,
            icon_size='28dp',
            icon_gravity='center',
            style='tonal-button',
            size_x=dp(52),
            size_y=dp(48),
            on_release=lambda *_: self.vm.restart_level(),
        )
        hud.add_widget(self.face_btn)

        hud.add_widget(StyledBoxLayout(size_x='fill', size_y=1))

        # Справа — количество сдвигов ящиков
        self.pushes_display = StyledSegmentDisplay(
            display_text=self.vm.pushes_text,
            render_mode='led_red',
            size_x=dp(110),
            size_y=dp(48),
        )
        hud.add_widget(self.pushes_display)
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
            cell_size=44.0,
            spacing=1.5,
            background_color=self.vm.current_bg_color,
            selection_mode='none',
            box_select_button='none',
            pan_button='middle',
            camera_follow_selection=False,
            auto_fit=True,
            auto_tick=True,
            viewer_team=None,
            size_x='fill',
            size_y='fill',
        )
        self.add_widget(self.game_map)

    def _bind_viewmodel(self) -> None:
        self.vm.bind(
            moves_text=lambda _vm, val: setattr(self.moves_display, 'display_text', val),
            pushes_text=lambda _vm, val: setattr(self.pushes_display, 'display_text', val),
            face_icon=lambda _vm, val: setattr(self.face_btn, 'icon', val),
            status_key=lambda _vm, val: setattr(self.status_lbl, 'text', val),
            status_args=lambda _vm, val: setattr(self.status_lbl, 'tr_args', dict(val)),
            selected_level=self._sync_level_dropdown,
            on_dialog=self._on_vm_dialog,
            on_theme_changed=self._on_vm_theme_changed,
        )

    def _sync_level_dropdown(self, _vm: Any, idx: int) -> None:
        if int(self.level_dropdown.value) != int(idx):
            self.level_dropdown.value = int(idx)

    def _on_toolbar_action(self, tool_id: str) -> None:
        if tool_id == 'undo':
            self.vm.undo()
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

    def _bind_input(self) -> None:
        Window.bind(on_key_down=self._on_key_down)
        self.game_map.bind(on_touch_down=self._on_touch_down, on_touch_up=self._on_touch_up)

    def _on_key_down(self, _window: Any, key: int, scancode: int, *_args: Any) -> bool:
        if any(isinstance(w, StyledPopup) for w in Window.children):
            return False

        if key in (273, 119, 1094) or scancode == 26:     # Up / W / Ц
            self.vm.move(-1, 0)
            return True
        if key in (274, 115, 1099) or scancode == 22:     # Down / S / Ы
            self.vm.move(1, 0)
            return True
        if key in (276, 97, 1092) or scancode == 4:       # Left / A / Ф
            self.vm.move(0, -1)
            return True
        if key in (275, 100, 1074) or scancode == 7:      # Right / D / В
            self.vm.move(0, 1)
            return True
        if key in (122, 1103, 8) or scancode == 29:       # Z / Я / Backspace — Undo
            self.vm.undo()
            return True
        if key in (114, 1082) or scancode == 21:          # R / К — рестарт уровня
            self.vm.restart_level()
            return True
        return False

    def _on_touch_down(self, widget: Any, touch: Any) -> bool:
        if widget.collide_point(*touch.pos):
            self._touch_start = touch.pos
        return False

    def _on_touch_up(self, _widget: Any, touch: Any) -> bool:
        if not self._touch_start:
            return False
        dx = touch.x - self._touch_start[0]
        dy = touch.y - self._touch_start[1]
        self._touch_start = None

        if max(abs(dx), abs(dy)) < dp(20):
            return False
        if abs(dx) > abs(dy):
            self.vm.move(0, 1 if dx > 0 else -1)
        else:
            self.vm.move(-1 if dy > 0 else 1, 0)
        return True

    def _on_vm_dialog(self, _vm: Any, kind: str, payload: dict[str, Any]) -> None:
        if kind == 'win':
            self._show_win_popup(payload)

    def _show_win_popup(self, data: dict[str, Any]) -> None:
        actions: list[dict[str, Any]] = [
            {'text': 'sokoban.popup.btn.close', 'style': 'text-button'},
            {
                'text': 'sokoban.popup.btn.replay',
                'style': 'outlined-button',
                'on_release': lambda _p: self.vm.restart_level(),
            },
        ]
        if data.get('has_next'):
            actions.append({
                'text': 'sokoban.popup.btn.next',
                'style': 'button',
                'on_release': lambda _p: self.vm.next_level(),
            })

        StyledPopup(
            title='sokoban.popup.win.title',
            show_close_button=True,
            size_x=dp(420),
            size_y='auto',
            content_widget=StyledLabel(
                text='sokoban.popup.win.body',
                tr_args={
                    'level': data['level'],
                    'moves': data['moves'],
                    'pushes': data['pushes'],
                },
                style='body-medium',
                size_x='fill',
                size_y='auto',
            ),
            actions=actions,
        ).open()

    def _show_rules_popup(self) -> None:
        StyledPopup(
            title='sokoban.popup.rules.title',
            show_close_button=True,
            size_x=dp(440),
            size_y='auto',
            content_widget=StyledLabel(
                text='sokoban.popup.rules.body',
                style='body-medium',
                size_x='fill',
                size_y='auto',
            ),
            actions=[{'text': 'sokoban.popup.btn.ok', 'style': 'button'}],
        ).open()
