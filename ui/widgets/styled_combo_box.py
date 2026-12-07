"""
StyledComboBox — editable Material 3 combo box with live filtering and
virtualized dropdown list (`StyledRecycleView` + `StyledRecycleListAdapter`).
"""
from __future__ import annotations

import weakref
from typing import Any

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.factory import Factory
from kivy.metrics import dp, sp
from kivy.properties import (
    BooleanProperty,
    ColorProperty,
    ListProperty,
    NumericProperty,
    ObjectProperty,
    OptionProperty,
    StringProperty,
    VariableListProperty,
)
from kivy.uix.boxlayout import BoxLayout

from ..mixins.styled_widget_mixin import StyledWidgetMixin
from .list import StyledListItem
from .menu.menu import StyledMenu
from .recycle.styled_recycle_list_adapter import StyledRecycleListAdapter
from .recycle.styled_recycle_view import StyledRecycleView
from .styled_button import StyledButton
from .styled_icon import StyledIcon
from .styled_label import StyledLabel
from .styled_text_input import StyledTextInput


class _ComboBoxPopup(StyledWidgetMixin, BoxLayout):
    """Floating popup panel hosting a virtualized `StyledRecycleView`."""

    _open_popups: weakref.WeakSet = weakref.WeakSet()

    @classmethod
    def close_all(cls) -> None:
        for p in list(cls._open_popups):
            p.close()

    def __init__(self, owner: "StyledComboBox", theme=None, **kwargs):
        if theme is None:
            theme = getattr(owner, '_style_theme', None)
        self._theme_is_explicit = theme is not None

        kwargs.setdefault('style', owner.menu_style)
        kwargs.setdefault('orientation', 'vertical')
        kwargs.setdefault('size_hint', (None, None))
        kwargs.setdefault('padding', [dp(4), dp(4), dp(4), dp(4)])

        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        super().__init__(**kwargs)
        self._owner = owner
        self.is_open = False
        self._highlighted_index: int = -1
        self._touch_bound = False
        self._key_bound = False
        self._resize_bound = False

        self.adapter = StyledRecycleListAdapter(
            items=[],
            selection_mode='single',
            item_style=owner.item_style,
            show_separator=owner.show_separators,
            separator_inset=owner.separator_inset,
            on_click_index=self._on_row_clicked,
            item_factory=owner.item_factory,
            item_binder=owner.item_binder,
        )

        self.rv = StyledRecycleView(
            theme=theme,
            style='',
            adapter=self.adapter,
            padding_x=dp(2),
            padding_top=dp(2),
            padding_bottom=dp(2),
            spacing=0,
            size_hint=(1, 1),
        )
        self.add_widget(self.rv)

        self._empty_label = StyledLabel(
            theme=theme,
            text=owner.empty_text,
            style='body-small',
            size_hint=(1, None),
            height=dp(36),
            halign='center',
            valign='middle',
        )
        self._empty_label.bind(size=lambda w, s: setattr(w, 'text_size', s))

        self.bind(pos=self._redraw, size=self._redraw)
        self._init_style(theme, explicit)

    def _on_row_clicked(self, index: int, item_data: dict, view: StyledListItem):
        if self._owner is not None:
            self._owner._on_popup_item_selected(item_data)

    def update_items(self, normalized_items: list[dict], selected_value: Any):
        self.adapter.set_items(normalized_items)
        self.adapter.clear_selection()
        self._highlighted_index = -1

        if selected_value is not None:
            for i, row in enumerate(normalized_items):
                if row.get('value') == selected_value:
                    self.adapter.select(row.get('item_id', selected_value))
                    self._highlighted_index = i
                    break

        if not normalized_items:
            if self.rv.parent is not None:
                self.remove_widget(self.rv)
            if self._empty_label.parent is None:
                self.add_widget(self._empty_label)
            self._empty_label.text = self._owner.empty_text
        else:
            if self._empty_label.parent is not None:
                self.remove_widget(self._empty_label)
            if self.rv.parent is None:
                self.add_widget(self.rv)

        self._recompute_geometry()
        Clock.schedule_once(lambda dt: self.rv._layout_visible(), -1)

    def move_selection(self, delta: int) -> None:
        items = self.adapter.items
        if not items:
            return
        if self._highlighted_index < 0:
            new_idx = 0 if delta > 0 else len(items) - 1
        else:
            new_idx = (self._highlighted_index + delta) % len(items)

        self._highlighted_index = new_idx
        row = items[new_idx]
        self.adapter.clear_selection()
        self.adapter.select(row.get('item_id', row.get('value')))
        self._scroll_to_index(new_idx)

    def _scroll_to_index(self, index: int) -> None:
        rv = self.rv
        total = len(self.adapter.items)
        if total <= 1 or rv.height <= 0:
            return
        item_h = self._owner.item_height if self._owner else dp(36)
        content_h = total * item_h
        if content_h <= rv.height:
            return

        target_top = index * item_h
        target_bottom = target_top + item_h
        max_scroll = content_h - rv.height
        current_top = (1.0 - rv.scroll_y) * max_scroll

        if target_top < current_top:
            rv.scroll_y = max(0.0, min(1.0, 1.0 - target_top / max_scroll))
        elif target_bottom > current_top + rv.height:
            rv.scroll_y = max(0.0, min(1.0, 1.0 - (target_bottom - rv.height) / max_scroll))
        rv._layout_visible()

    def confirm_selection(self) -> bool:
        items = self.adapter.items
        if 0 <= self._highlighted_index < len(items):
            self._on_row_clicked(self._highlighted_index, items[self._highlighted_index], None)
            return True
        return False

    def _recompute_geometry(self):
        owner = self._owner
        if owner is None:
            return

        if owner.menu_width_mode == 'field':
            w = owner.width
        elif owner.menu_width_mode == 'fixed':
            w = owner.menu_fixed_width
        else:
            w = max(owner.width, owner.menu_min_width)
        self.width = w

        _, pt, _, pb = self.padding
        count = len(self.adapter.items)
        if count == 0:
            content_h = self._empty_label.height + pt + pb
        else:
            content_h = count * owner.item_height + pt + pb + dp(4)
        self.height = min(content_h, owner.menu_max_height)

        ax, ay = owner.to_window(owner.x, owner.y)
        aw, ah = owner.width, owner.height
        win_w, win_h = Window.width, Window.height
        gap = dp(4)

        below_y = ay - self.height - gap
        above_y = ay + ah + gap

        if owner.menu_side == 'top':
            y = above_y if above_y + self.height <= win_h - gap else below_y
        else:
            y = below_y if below_y >= gap else above_y

        y = max(gap, min(win_h - self.height - gap, y))
        x = max(gap, min(win_w - self.width - gap, ax))

        self.pos = (x, y)
        self._redraw()

    def open(self):
        StyledMenu.close_all_menus()
        _ComboBoxPopup.close_all()

        self._recompute_geometry()
        self.opacity = 0
        self.is_open = True
        _ComboBoxPopup._open_popups.add(self)
        if self.parent is None:
            Window.add_widget(self)

        Clock.schedule_once(lambda dt: self._recompute_geometry(), -1)
        Clock.schedule_once(lambda dt: self.rv._layout_visible(), -1)
        Animation(opacity=1, d=0.12, t='out_cubic').start(self)
        Clock.schedule_once(lambda dt: self._bind_dismiss(), 0)

    def close(self):
        _ComboBoxPopup._open_popups.discard(self)
        if not self.is_open and self.parent is None:
            return
        self.is_open = False
        self._unbind_dismiss()
        if self.parent is not None:
            Window.remove_widget(self)
        if self._owner is not None:
            self._owner._on_popup_closed()

    def _bind_dismiss(self):
        if not self._touch_bound:
            Window.bind(on_touch_down=self._on_window_touch)
            self._touch_bound = True
        if not self._key_bound:
            Window.bind(on_key_down=self._on_window_key)
            self._key_bound = True
        if not self._resize_bound:
            Window.bind(size=self._on_window_resize)
            self._resize_bound = True

    def _unbind_dismiss(self):
        if self._touch_bound:
            Window.unbind(on_touch_down=self._on_window_touch)
            self._touch_bound = False
        if self._key_bound:
            Window.unbind(on_key_down=self._on_window_key)
            self._key_bound = False
        if self._resize_bound:
            Window.unbind(size=self._on_window_resize)
            self._resize_bound = False

    def _on_window_touch(self, window, touch):
        if not self.is_open:
            return False
        if self.collide_point(*touch.pos):
            return False
        if self._owner is not None and self._owner.collide_point(*touch.pos):
            return False
        self.close()
        return False

    def _on_window_key(self, window, key, scancode, codepoint, modifiers):
        if self.is_open and key == 27:
            self.close()
            return True
        return False

    def _on_window_resize(self, *a):
        if self.is_open:
            self._recompute_geometry()


class StyledComboBox(StyledWidgetMixin, BoxLayout):
    """Editable Material 3 combo box with live filtering."""

    # --- text & input ---
    text = StringProperty('')
    hint_text = StringProperty('')
    hint_color = ColorProperty([0, 0, 0, 0.6])
    font_size = NumericProperty(sp(16))
    bold = BooleanProperty(False)
    color = ColorProperty([0, 0, 0, 1])
    readonly = BooleanProperty(False)

    # --- icons & buttons ---
    icon = StringProperty('')
    trailing_icon = StringProperty('chevron-down')
    clear_icon = StringProperty('close')
    allow_clear = BooleanProperty(True)
    icon_size = NumericProperty(dp(20))

    # --- layout ---
    padding = VariableListProperty([dp(12), dp(4), dp(6), dp(4)])
    spacing = NumericProperty(dp(6))

    # --- data & filtering ---
    items = ListProperty([])
    value = ObjectProperty(None, allownone=True)
    value_key = StringProperty('value')
    text_key = StringProperty('text')
    secondary_key = StringProperty('secondary_text')
    icon_key = StringProperty('icon')
    filter_on_type = BooleanProperty(True)
    filter_delay = NumericProperty(0.12)
    allow_custom_value = BooleanProperty(False)
    filter_fn = ObjectProperty(None, allownone=True)
    empty_text = StringProperty('common.empty')
    translate_items = BooleanProperty(True)

    # --- popup / list appearance ---
    menu_style = StringProperty('list-panel')
    item_style = StringProperty('list-item')
    item_height = NumericProperty(dp(36))
    show_separators = BooleanProperty(False)
    separator_inset = NumericProperty(0)
    menu_max_height = NumericProperty(dp(260))
    menu_min_width = NumericProperty(dp(180))
    menu_width_mode = OptionProperty('field', options=('field', 'auto', 'fixed'))
    menu_fixed_width = NumericProperty(dp(240))
    menu_side = OptionProperty('bottom', options=('bottom', 'top'))
    item_factory = ObjectProperty(None, allownone=True)
    item_binder = ObjectProperty(None, allownone=True)

    __events__ = ('on_select', 'on_open', 'on_close')

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        kwargs.setdefault('style', 'dropdown')
        kwargs.setdefault('orientation', 'horizontal')
        kwargs.setdefault('size_hint', (None, None))
        kwargs.setdefault('width', dp(240))
        kwargs.setdefault('height', dp(40))
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        self._popup: _ComboBoxPopup | None = None
        self._syncing_text = False
        self._filter_ev = None
        self._user_typing = False
        self._kb_bound = False

        super().__init__(**kwargs)

        self._lead_icon = StyledIcon(
            asset=self.icon,
            icon_size=self.icon_size,
            size_hint=(None, None),
            size=(self.icon_size, self.icon_size),
            pos_hint={'center_y': 0.5},
        )
        if self.icon:
            self.add_widget(self._lead_icon)

        self._input = StyledTextInput(
            theme=theme,
            style='',
            text=self.text,
            hint_text=self.hint_text,
            auto_translate=self.auto_translate,
            font_size=self.font_size,
            bold=self.bold,
            readonly=self.readonly,
            multiline=False,
            size_hint=(1, 1),
            padding=[dp(4), dp(6), dp(4), dp(6)],
        )
        self._input.bind(
            text=self._on_input_text,
            focus=self._on_input_focus,
            on_text_validate=self._on_input_validate,
        )
        self.add_widget(self._input)

        self._clear_btn = StyledButton(
            theme=theme,
            icon=self.clear_icon,
            style='icon-button',
            size_hint=(None, None),
            size=(dp(28), dp(28)),
            icon_size=dp(16),
            pos_hint={'center_y': 0.5},
            on_release=lambda *_: self.clear(),
        )

        self._arrow_btn = StyledButton(
            theme=theme,
            icon=self.trailing_icon,
            style='icon-button',
            size_hint=(None, None),
            size=(dp(28), dp(28)),
            icon_size=self.icon_size,
            pos_hint={'center_y': 0.5},
            on_release=lambda *_: self.toggle_menu(),
        )
        self.add_widget(self._arrow_btn)

        self.bind(
            pos=self._redraw,
            size=self._redraw,
            text=self._on_prop_text,
            hint_text=lambda _, v: setattr(self._input, 'hint_text', v),
            hint_color=self._apply_content_color,
            auto_translate=lambda _, v: setattr(self._input, 'auto_translate', v),
            font_size=lambda _, v: setattr(self._input, 'font_size', v),
            bold=lambda _, v: setattr(self._input, 'bold', v),
            color=self._apply_content_color,
            readonly=lambda _, v: setattr(self._input, 'readonly', v),
            icon=self._sync_lead_icon,
            trailing_icon=lambda _, v: setattr(self._arrow_btn, 'icon', v),
            clear_icon=lambda _, v: setattr(self._clear_btn, 'icon', v),
            allow_clear=self._sync_clear_button,
            disabled=self._on_disabled_changed,
        )

        self._init_style(theme, explicit)
        if self.value is not None:
            self._rebuild_from_value()
        self._apply_content_color()
        self._sync_clear_button()
        self._redraw()

    # ------------------------------------------------------------------ #
    #  Content colour
    # ------------------------------------------------------------------ #

    def _apply_content_color(self, *a):
        if not hasattr(self, '_input'):
            return

        c = tuple(self.color) if self.color else (0, 0, 0, 1)
        if c == (0, 0, 0, 1) or (len(c) >= 4 and c[3] <= 0.01):
            theme = self._style_theme
            if theme is not None:
                palette = getattr(theme, 'palette', None) or {}
                c = tuple(palette.get('on_surface', (0.9, 0.9, 0.9, 1.0)))
            else:
                c = (0.9, 0.9, 0.9, 1.0)

        hc = tuple(self.hint_color)

        self._input.color = c
        self._input.foreground_color = c
        if hasattr(self._input, 'hint_text_color'):
            self._input.hint_text_color = hc

        if hasattr(self, '_lead_icon') and self._lead_icon is not None:
            self._lead_icon.icon_color = c
        if hasattr(self, '_clear_btn') and self._clear_btn is not None:
            self._clear_btn.color = c
        if hasattr(self, '_arrow_btn') and self._arrow_btn is not None:
            self._arrow_btn.color = c

    def _on_style_applied(self, *a):
        super()._on_style_applied(*a)
        self._apply_content_color()
        if self._popup is not None:
            self._popup.close()
            self._popup = None

    # ------------------------------------------------------------------ #
    #  Internal widgets & state sync
    # ------------------------------------------------------------------ #

    def _tr_item_text(self, raw: str) -> str:
        if not raw or not getattr(self, 'auto_translate', True) or not self.translate_items:
            return raw
        store = self._get_store() if hasattr(self, '_get_store') else None
        if store is None or not getattr(store, 'has_translations', True):
            return raw
        translated = store.tr(raw, default=raw)
        return translated if translated else raw

    def _sync_lead_icon(self, instance, value):
        if not hasattr(self, '_lead_icon'):
            return
        self._lead_icon.asset = value
        if value and self._lead_icon.parent is None:
            self.add_widget(self._lead_icon, index=len(self.children))
        elif not value and self._lead_icon.parent is not None:
            self.remove_widget(self._lead_icon)

    def _sync_clear_button(self, *a):
        if not hasattr(self, '_clear_btn'):
            return
        should_show = (
            self.allow_clear
            and not self.disabled
            and not self.readonly
            and bool(self.text)
        )
        if should_show and self._clear_btn.parent is None:
            idx = self.children.index(self._arrow_btn) + 1 if self._arrow_btn in self.children else 0
            self.add_widget(self._clear_btn, index=idx)
        elif not should_show and self._clear_btn.parent is not None:
            self.remove_widget(self._clear_btn)

    def _on_disabled_changed(self, instance, value):
        if not hasattr(self, '_input'):
            return
        self._input.disabled = value
        self._arrow_btn.disabled = value
        self._clear_btn.disabled = value
        self._sync_clear_button()
        self._redraw()

    # ------------------------------------------------------------------ #
    #  Keyboard navigation & commit
    # ------------------------------------------------------------------ #

    def _bind_keyboard(self):
        if not self._kb_bound:
            Window.bind(on_key_down=self._on_key_down)
            self._kb_bound = True

    def _unbind_keyboard(self):
        if self._kb_bound:
            Window.unbind(on_key_down=self._on_key_down)
            self._kb_bound = False

    def _on_key_down(self, window, key, scancode, codepoint, modifiers):
        popup_open = self._popup is not None and self._popup.is_open
        if not self._input.focus and not popup_open:
            return False

        # Up (273) / Down (274)
        if key in (273, 274):
            if not popup_open:
                self.open_menu()
            else:
                self._popup.move_selection(-1 if key == 273 else 1)
            return True

        # Enter (13) / Numpad Enter (271)
        if key in (13, 271):
            if popup_open and self._popup.confirm_selection():
                return True
            self._commit_text_input()
            return True

        return False

    def _commit_text_input(self):
        query = self.text.strip().lower()
        if query:
            for idx, spec in enumerate(self.items):
                row = self._normalize_item(spec, idx)
                if row['text'].strip().lower() == query:
                    self._on_popup_item_selected(row)
                    return

        if self.allow_custom_value:
            self.value = self.text if self.text else None
            self.close_menu()
            self.dispatch('on_select', self.value, None)
            return

        self.close_menu()
        if not self.text:
            self.value = None
        else:
            self._rebuild_from_value()

    # ------------------------------------------------------------------ #
    #  Text sync
    # ------------------------------------------------------------------ #

    def _on_prop_text(self, instance, value):
        if not hasattr(self, '_input'):
            return
        if self._input.text != value:
            was_syncing = self._syncing_text
            self._syncing_text = True
            try:
                self._input.text = value
            finally:
                self._syncing_text = was_syncing
        self._sync_clear_button()


    def _on_input_text(self, instance, value):
        if self._syncing_text:
            return
        if self.text != value:
            self._syncing_text = True
            try:
                self.text = value
            finally:
                self._syncing_text = False
        self._sync_clear_button()

        if self.disabled or self.readonly:
            return

        if self.filter_on_type:
            if self._filter_ev is not None:
                self._filter_ev.cancel()
            self._filter_ev = Clock.schedule_once(
                lambda dt: self._apply_filter_and_open(),
                self.filter_delay,
            )

    def _on_input_focus(self, instance, focused):
        self._user_typing = focused
        self.focused = focused or (self._popup is not None and self._popup.is_open)
        self._redraw()
        if focused:
            self._bind_keyboard()
        else:
            if not (self._popup is not None and self._popup.is_open):
                self._unbind_keyboard()
            Clock.schedule_once(self._handle_focus_lost, 0.05)

    def _handle_focus_lost(self, *a):
        if self._input.focus:
            return
        if self._popup is not None and self._popup.is_open:
            return
        if self.allow_custom_value:
            self.value = self.text if self.text else None
        else:
            if not self.text:
                self.value = None
            else:
                self._rebuild_from_value()

    def _on_input_validate(self, instance):
        self._commit_text_input()


    # ------------------------------------------------------------------ #
    #  Filtering & Data Normalization
    # ------------------------------------------------------------------ #

    def _normalize_item(self, spec: Any, idx: int) -> dict:
        if isinstance(spec, dict):
            raw_text = str(spec.get(self.text_key, ''))
            raw_sec = str(spec.get(self.secondary_key, ''))
            val = spec.get(self.value_key, raw_text)
            return {
                'text': self._tr_item_text(raw_text),
                'secondary_text': self._tr_item_text(raw_sec),
                'icon': str(spec.get(self.icon_key, '')),
                'value': val,
                'item_id': str(spec.get('item_id', val if val is not None else idx)),
                '_raw': spec,
            }
        if isinstance(spec, (tuple, list)):
            raw_text = str(spec[0]) if spec else ''
            val = spec[1] if len(spec) > 1 else (spec[0] if spec else None)
            raw_sec = str(spec[2]) if len(spec) > 2 else ''
            return {
                'text': self._tr_item_text(raw_text),
                'secondary_text': self._tr_item_text(raw_sec),
                'icon': '',
                'value': val,
                'item_id': str(val if val is not None else idx),
                '_raw': spec,
            }
        raw_text = str(spec)
        return {
            'text': self._tr_item_text(raw_text),
            'secondary_text': '',
            'icon': '',
            'value': spec,
            'item_id': f'{idx}:{raw_text}',
            '_raw': spec,
        }

    def _get_filtered_items(self, query: str) -> list[dict]:
        q = query.strip().lower()
        result: list[dict] = []
        for idx, spec in enumerate(self.items):
            row = self._normalize_item(spec, idx)
            if callable(self.filter_fn):
                match = bool(self.filter_fn(spec, q))
            else:
                haystack = f"{row['text']} {row['secondary_text']}".lower()
                match = (q in haystack) if q else True
            if match:
                result.append(row)
        return result

    def _apply_filter_and_open(self):
        rows = self._get_filtered_items(self.text)
        self._ensure_popup()
        self._popup.update_items(rows, self.value)
        if not self._popup.is_open:
            self._popup.open()
            self._bind_keyboard()
            self.focused = True
            self._redraw()
            self.dispatch('on_open')

    # ------------------------------------------------------------------ #
    #  Popup lifecycle
    # ------------------------------------------------------------------ #

    def _ensure_popup(self):
        if self._popup is None:
            self._popup = _ComboBoxPopup(self, theme=self._style_theme)
        elif self._popup._style_theme is not self._style_theme:
            self._popup.theme = self._style_theme

    def toggle_menu(self):
        if self._popup is not None and self._popup.is_open:
            self.close_menu()
        else:
            self.open_menu()

    def open_menu(self):
        if self.disabled:
            return
        all_rows = self._get_filtered_items('')
        self._ensure_popup()
        self._popup.update_items(all_rows, self.value)
        if not self._popup.is_open:
            self._popup.open()
            self._bind_keyboard()
            self.focused = True
            self._redraw()
            self.dispatch('on_open')

    def close_menu(self):
        if self._popup is not None and self._popup.is_open:
            self._popup.close()

    def _on_popup_closed(self):
        self.focused = self._input.focus
        if not self._input.focus:
            self._unbind_keyboard()
        self._redraw()
        self.dispatch('on_close')

    def _on_popup_item_selected(self, item_data: dict):
        val = item_data.get('value')
        raw_spec = item_data.get('_raw', item_data)
        raw_text = (
            str(raw_spec.get(self.text_key, ''))
            if isinstance(raw_spec, dict)
            else str(raw_spec[0]) if isinstance(raw_spec, (tuple, list)) and raw_spec
            else str(raw_spec)
        )
        self._syncing_text = True
        try:
            self.value = val
            self.text = raw_text
        finally:
            self._syncing_text = False
        self._sync_clear_button()
        self.close_menu()
        self.dispatch('on_select', val, raw_spec)

    def clear(self):
        self._syncing_text = True
        try:
            self.value = None
            self.text = ''
        finally:
            self._syncing_text = False
        self._sync_clear_button()
        if self._popup is not None and self._popup.is_open:
            self._popup.update_items(self._get_filtered_items(''), None)
        self.dispatch('on_select', None, None)

    def _rebuild_from_value(self):
        if self._syncing_text:
            return
        raw_target = ''
        if self.value is not None:
            for idx, spec in enumerate(self.items):
                row = self._normalize_item(spec, idx)
                if row['value'] == self.value:
                    raw_spec = row['_raw']
                    raw_target = (
                        str(raw_spec.get(self.text_key, ''))
                        if isinstance(raw_spec, dict)
                        else str(raw_spec[0]) if isinstance(raw_spec, (tuple, list)) and raw_spec
                        else str(raw_spec)
                    )
                    break
        elif self.allow_custom_value and self.text:
            return

        self._syncing_text = True
        try:
            self.text = raw_target
        finally:
            self._syncing_text = False
        self._sync_clear_button()

    def retranslate_ui(self) -> None:
        if self._syncing_text or self._user_typing or not self.auto_translate:
            return
        if self.value is not None:
            self._syncing_text = True
            try:
                self._rebuild_from_value()
            finally:
                self._syncing_text = False
        if self._popup is not None:
            self._popup._empty_label.auto_translate = self.auto_translate
            self._popup._empty_label.text = self.empty_text
            if self._popup.is_open:
                self.close_menu()

    def on_value(self, instance, value):
        if self._syncing_text:
            return
        self._rebuild_from_value()

    def on_items(self, instance, value):
        if self._syncing_text:
            return
        if self.value is not None:
            self._rebuild_from_value()

    def on_parent(self, instance, parent):
        super().on_parent(instance, parent)
        if parent is None:
            if self._filter_ev is not None:
                self._filter_ev.cancel()
            self._unbind_keyboard()
            self.close_menu()

    def on_select(self, value, item):
        pass

    def on_open(self):
        pass

    def on_close(self):
        pass

    # ------------------------------------------------------------------ #
    #  AutoSizeMixin contract
    # ------------------------------------------------------------------ #

    def _measure_content(self):
        if not hasattr(self, '_input'):
            return (0, 0)

        l, t, r, b = self.padding
        lead = self.icon_size if self.icon else 0
        trail = self.icon_size if getattr(self, '_arrow_btn', None) is not None else 0
        gap_l = self.spacing if self.icon else 0
        gap_r = self.spacing if getattr(self, '_arrow_btn', None) is not None else 0
        clear_w = dp(28) if (
            self.allow_clear and getattr(self, '_clear_btn', None) is not None
            and self._clear_btn.parent is not None
        ) else 0

        input_min_w = dp(80)
        w = lead + gap_l + input_min_w + clear_w + gap_r + trail + l + r

        line_h = max(
            float(getattr(self._input, 'minimum_height', 0) or 0),
            float(self.font_size) * 1.4,
            dp(32),
        )
        line_h = min(line_h, dp(48))

        h = line_h + t + b
        return (w, h)

    def _subscribe_content(self):
        if not hasattr(self, '_input'):
            return
        self._input.bind(
            minimum_height=self._update_size,
            font_size=self._update_size,
        )
        self.bind(
            hint_text=self._update_size,
            text=self._update_size,
            icon=self._update_size,
            font_size=self._update_size,
        )
        if getattr(self, '_arrow_btn', None) is not None:
            self._arrow_btn.bind(width=self._update_size)

    def _unsubscribe_content(self):
        if not hasattr(self, '_input'):
            return
        self._input.unbind(
            minimum_height=self._update_size,
            font_size=self._update_size,
        )
        self.unbind(
            hint_text=self._update_size,
            text=self._update_size,
            icon=self._update_size,
            font_size=self._update_size,
        )
        if getattr(self, '_arrow_btn', None) is not None:
            self._arrow_btn.unbind(width=self._update_size)


Factory.register('StyledComboBox', cls=StyledComboBox)
