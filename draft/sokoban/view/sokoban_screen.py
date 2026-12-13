from __future__ import annotations

from typing import Any

from kivy.core.window import Window
from kivy.metrics import dp

from ui_kit import StyledBoxLayout, StyledButton, StyledLabel, Theme, UI
from ui_kit.dialogs.styled_popup import StyledPopup
from ui_kit.dialogs.theme_picker_dialog import ThemePickerDialog
from ui_kit.game.tilemap.tilemap_view import TileMapView
from ui_kit.widgets.styled_combo_box import StyledComboBox
from ui_kit.widgets.styled_dropdown import StyledDropdown
from ui_kit.widgets.styled_timer import StyledSegmentDisplay
from ui_kit.widgets.styled_tool_bar import StyledToolBar
from draft.sokoban.viewmodel.sokoban_vm import SokobanViewModel


_SWIPE_AXIS_BIAS = 1.4
_SWIPE_MIN_DISTANCE_DP = 20


class SokobanScreen(StyledBoxLayout):
    """Экран Сокобана: выбор/ввод уровня, Undo, клавиатура (удержание) и свайпы."""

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
        # Стек зажатых направлений. Верхний — активное. При удержании двух
        # клавиш приоритет у последней нажатой; при отпускании — возврат
        # к предыдущей зажатой.
        self._dir_stack: list[tuple[int, int]] = []
        self._build_toolbar()
        self._build_hud()
        self._build_board_area()
        self._bind_viewmodel()
        self._bind_input()

    # ------------------------------------------------------------------ #
    #  UI
    # ------------------------------------------------------------------ #

    def _build_toolbar(self) -> None:
        top_bar = StyledToolBar(height=dp(48), tool_action=self._on_toolbar_action)

        level_items = [
            {'text': f'{i + 1}', 'value': i}
            for i in range(self.vm.world.level_count)
        ]
        self.level_combo = StyledComboBox(
            style='outlined-button',
            allow_clear=False,
            size_x="120dp",
            size_y="fill",
            padding=[dp(16), dp(8), dp(16), dp(8)],
            item_height=dp(32),
            menu_width_mode='field',
            menu_max_height=dp(400),
            auto_translate=False,
            items=level_items,
            value=int(self.vm.selected_level),
            on_select=self._on_level_selected,
        )
        top_bar.add_widget(self.level_combo)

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
            padding=[dp(16), dp(8), dp(16), dp(8)],
            auto_translate=False,
            size_x="88dp",
            size_y="fill",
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

        self.moves_display = StyledSegmentDisplay(
            display_text=self.vm.moves_text,
            render_mode='led_red',
            size_x=dp(110),
            size_y=dp(48),
        )
        hud.add_widget(self.moves_display)

        hud.add_widget(StyledBoxLayout(size_x='fill', size_y=1))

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
            background_shader='radar',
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
            selected_level=self._sync_level_combo,
            on_dialog=self._on_vm_dialog,
            on_theme_changed=self._on_vm_theme_changed,
        )

    def _sync_level_combo(self, _vm: Any, idx: int) -> None:
        if self.level_combo.value != int(idx):
            self.level_combo.value = int(idx)

    def _on_level_selected(self, _cb: Any, value: Any, raw_item: Any) -> None:
        if value is None:
            return
        if raw_item is not None:
            self.vm.select_level(int(value))
            return

        raw_str = str(value).strip().lower()
        if raw_str in self.vm.world.level_ids:
            idx = self.vm.world.level_ids.index(raw_str)
            self.vm.select_level(idx)
            self.level_combo.value = idx
            return

        digits = ''.join(ch for ch in raw_str if ch.isdigit())
        if digits:
            idx = max(0, min(self.vm.world.level_count - 1, int(digits) - 1))
            self.vm.select_level(idx)
            self.level_combo.value = idx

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

    # ------------------------------------------------------------------ #
    #  Ввод: удержание клавиши (стек + held) и одиночные свайпы
    # ------------------------------------------------------------------ #

    def _bind_input(self) -> None:
        Window.bind(on_key_down=self._on_key_down, on_key_up=self._on_key_up)
        self.game_map.bind(on_touch_down=self._on_touch_down, on_touch_up=self._on_touch_up)

    def _is_text_input_focused(self) -> bool:
        for root in (self, *Window.children):
            for widget in root.walk(restrict=True):
                if bool(getattr(widget, 'focus', False)):
                    return True
        return False

    def _key_to_dir(self, key: int, scancode: int) -> tuple[int, int] | None:
        if key in (273, 119, 1094) or scancode == 26:     # Up / W / Ц
            return (-1, 0)
        if key in (274, 115, 1099) or scancode == 22:     # Down / S / Ы
            return (1, 0)
        if key in (276, 97, 1092) or scancode == 4:       # Left / A / Ф
            return (0, -1)
        if key in (275, 100, 1074) or scancode == 7:      # Right / D / В
            return (0, 1)
        return None

    def _on_key_down(self, _window: Any, key: int, scancode: int, *_args: Any) -> bool:
        if any(isinstance(w, StyledPopup) for w in Window.children):
            return False
        if self._is_text_input_focused():
            return False

        d = self._key_to_dir(key, scancode)
        if d is not None:
            # Автоповтор ОС игнорируем: если направление уже зажато — ничего.
            if d not in self._dir_stack:
                self._dir_stack.append(d)
                self.vm.set_held_direction(d[0], d[1], True)
            return True

        if key in (122, 1103, 8) or scancode == 29:       # Z / Я / Backspace — Undo
            self._release_all()
            self.vm.undo()
            return True
        if key in (114, 1082) or scancode == 21:          # R / К — рестарт
            self._release_all()
            self.vm.restart_level()
            return True
        return False

    def _on_key_up(self, _window: Any, key: int, scancode: int, *_args: Any) -> bool:
        d = self._key_to_dir(key, scancode)
        if d is None:
            return False

        if d in self._dir_stack:
            self._dir_stack.remove(d)

        if self._dir_stack:
            # Есть ещё зажатая клавиша — переключаемся на неё.
            top = self._dir_stack[-1]
            self.vm.set_held_direction(top[0], top[1], True)
        else:
            # Все клавиши отпущены.
            self.vm.set_held_direction(0, 0, False)
        return True

    def _release_all(self) -> None:
        self._dir_stack.clear()
        self.vm.set_held_direction(0, 0, False)

    # ------------------------------------------------------------------ #
    #  Свайпы — одиночный шаг с гистерезисом по осям
    # ------------------------------------------------------------------ #

    def _on_touch_down(self, widget: Any, touch: Any) -> bool:
        if widget.collide_point(*touch.pos):
            self._touch_start = touch.pos
        return False

    def _on_touch_up(self, _widget: Any, touch: Any) -> bool:
        start = self._touch_start
        self._touch_start = None
        if start is None:
            return False

        dx = touch.x - start[0]
        dy = touch.y - start[1]

        if max(abs(dx), abs(dy)) < dp(_SWIPE_MIN_DISTANCE_DP):
            return False

        if abs(dx) > abs(dy) * _SWIPE_AXIS_BIAS:
            self.vm.move(0, 1 if dx > 0 else -1)
        elif abs(dy) > abs(dx) * _SWIPE_AXIS_BIAS:
            self.vm.move(-1 if dy > 0 else 1, 0)
        return True

    # ------------------------------------------------------------------ #
    #  Диалоги
    # ------------------------------------------------------------------ #

    def _on_vm_dialog(self, _vm: Any, kind: str, payload: dict[str, Any]) -> None:
        if kind == 'win':
            self._show_win_popup(payload)
        elif kind == 'deadlock':
            self._show_deadlock_popup(payload)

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

    def _show_deadlock_popup(self, data: dict[str, Any]) -> None:
        actions: list[dict[str, Any]] = [
            {'text': 'sokoban.popup.btn.close', 'style': 'text-button'},
        ]
        if data.get('can_undo'):
            actions.append({
                'text': 'sokoban.toolbar.undo',
                'style': 'outlined-button',
                'on_release': lambda _p: self.vm.undo(),
            })
        actions.append({
            'text': 'sokoban.popup.btn.replay',
            'style': 'button',
            'on_release': lambda _p: self.vm.restart_level(),
        })

        StyledPopup(
            title='sokoban.popup.deadlock.title',
            show_close_button=True,
            size_x=dp(420),
            size_y='auto',
            content_widget=StyledLabel(
                text='sokoban.popup.deadlock.body',
                tr_args={
                    'level': data['level'],
                    'moves': data['moves'],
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