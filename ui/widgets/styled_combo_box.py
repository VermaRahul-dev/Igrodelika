"""
StyledComboBox — editable Material 3 combo box with live filtering and
virtualized dropdown list (`StyledRecycleView` + `StyledRecycleListAdapter`).

Designed for both small option lists and large datasets (thousands of DB
records, icons, resources) without lag.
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

from  ..mixins.styled_widget_mixin import StyledWidgetMixin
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

    def __init__(
        self,
        owner: StyledComboBox,
        theme=None,
        **kwargs,
    ):
        self._theme_is_explicit = theme is not None
        kwargs.setdefault('style', owner.menu_style)
        kwargs.setdefault('style', '')
        kwargs.setdefault('orientation', 'vertical')
        kwargs.setdefault('size_hint', (None, None))
        kwargs.setdefault('padding', [dp(4), dp(4), dp(4), dp(4)])
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        super().__init__(**kwargs)
        self._owner = owner
        self.is_open = False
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
            adapter=self.adapter,
            padding_x=dp(4),
            padding_top=dp(2),
            padding_bottom=dp(2),
            spacing=0,
            size_hint=(1, 1),
        )
        self.add_widget(self.rv)

        self._empty_label = StyledLabel(
            text=owner.empty_text,
            style='body-small',
            size_hint=(1, None),
            height=dp(40),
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

        if selected_value is not None:
            for row in normalized_items:
                if row.get('value') == selected_value:
                    self.adapter.select(row.get('item_id', selected_value))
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

    def _recompute_geometry(self):
        owner = self._owner
        if owner is None:
            return

        # Ширина панели
        if owner.menu_width_mode == 'field':
            w = owner.width
        elif owner.menu_width_mode == 'fixed':
            w = owner.menu_fixed_width
        else:
            w = max(owner.width, owner.menu_min_width)
        self.width = w

        # Высота панели по количеству элементов (с ограничением max_height)
        _, pt, _, pb = self.padding
        count = len(self.adapter.items)
        if count == 0:
            content_h = self._empty_label.height + pt + pb
        else:
            row_h = owner.item_height
            content_h = count * row_h + pt + pb + dp(4)

        self.height = min(content_h, owner.menu_max_height)

        # Позиция относительно поля ввода (bottom / top + кламп к Window)
        ax, ay = owner.to_window(owner.x, owner.y)
        aw, ah = owner.width, owner.height
        win_w, win_h = Window.size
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
        # Если кликнули по самому полю ввода / его кнопкам — не дублируем закрытие
        if self._owner is not None and self._owner.collide_point(*touch.pos):
            return False

        self.close()
        return False

    def _on_window_key(self, window, key, scancode, codepoint, modifiers):
        if self.is_open and key == 27:  # Esc
            self.close()
            return True
        return False

    def _on_window_resize(self, *a):
        self.close()

class StyledComboBox(StyledWidgetMixin, BoxLayout):
    """
    Editable Material 3 combo box with live filtering and a virtualized
    dropdown list (`StyledRecycleView` + `StyledRecycleListAdapter`).
    """

    # --- text & input ---
    text = StringProperty('')
    hint_text = StringProperty('')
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
    items = ListProperty([])          # list[str | tuple | dict]
    value = ObjectProperty(None, allownone=True)
    value_key = StringProperty('value')
    text_key = StringProperty('text')
    secondary_key = StringProperty('secondary_text')
    icon_key = StringProperty('icon')
    filter_on_type = BooleanProperty(True)
    filter_delay = NumericProperty(0.12)
    allow_custom_value = BooleanProperty(False)
    filter_fn = ObjectProperty(None, allownone=True)  # (item, query) -> bool
    empty_text = StringProperty('common.empty')
    translate_items = BooleanProperty(True)

    # --- popup / list appearance ---
    menu_style = StringProperty('menu')
    item_style = StringProperty('list-item')
    item_height = NumericProperty(dp(44))
    show_separators = BooleanProperty(False)
    separator_inset = NumericProperty(0)
    menu_max_height = NumericProperty(dp(260))
    menu_min_width = NumericProperty(dp(180))
    menu_width_mode = OptionProperty(
        'field', options=('field', 'auto', 'fixed')
    )
    menu_fixed_width = NumericProperty(dp(240))
    menu_side = OptionProperty('bottom', options=('bottom', 'top'))
    item_factory = ObjectProperty(None, allownone=True)
    item_binder = ObjectProperty(None, allownone=True)

    __events__ = ('on_select', 'on_open', 'on_close')

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        kwargs.setdefault('style', 'combobox')
        kwargs.setdefault('orientation', 'horizontal')
        kwargs.setdefault('size_hint', (None, None))
        kwargs.setdefault('width', dp(240))
        kwargs.setdefault('height', dp(44))
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        self._popup: _ComboBoxPopup | None = None
        self._syncing_text = False
        self._filter_ev = None

        super().__init__(**kwargs)

        # 1. Ведущая иконка (опционально)
        self._lead_icon = StyledIcon(
            asset=self.icon,
            icon_size=self.icon_size,
            size_hint=(None, None),
            size=(self.icon_size, self.icon_size),
            pos_hint={'center_y': 0.5},
        )
        if self.icon:
            self.add_widget(self._lead_icon)

        # 2. Внутреннее поле ввода (без собственной рамки и фона)
        self._input = StyledTextInput(
            theme=theme,
            style='',
            text=self.text,
            hint_text=self.hint_text,
            auto_translate=self.auto_translate,
            font_size=self.font_size,
            bold=self.bold,
            color=self.color,
            readonly=self.readonly,
            multiline=False,
            size_hint=(1, 1),
            padding=[0, dp(8), 0, dp(8)],
        )
        self._input.bind(
            text=self._on_input_text,
            focus=self._on_input_focus,
            on_text_validate=self._on_input_validate,
        )
        self.add_widget(self._input)

        # 3. Кнопка очистки текста (показывается, когда есть текст)
        self._clear_btn = StyledButton(
            theme=theme,
            icon=self.clear_icon,
            style='icon-button',
            size_hint=(None, None),
            size=(dp(32), dp(32)),
            icon_size=dp(18),
            pos_hint={'center_y': 0.5},
            on_release=lambda *_: self.clear(),
        )

        # 4. Кнопка открытия списка (стрелка)
        self._arrow_btn = StyledButton(
            theme=theme,
            icon=self.trailing_icon,
            style='icon-button',
            size_hint=(None, None),
            size=(dp(32), dp(32)),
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
            auto_translate=lambda _, v: setattr(self._input, 'auto_translate', v),
            font_size=lambda _, v: setattr(self._input, 'font_size', v),
            bold=lambda _, v: setattr(self._input, 'bold', v),
            color=lambda _, v: setattr(self._input, 'color', v),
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
        self._sync_clear_button()
        self._redraw()
    # ------------------------------------------------------------------ #
    #  Internal widgets & state sync
    # ------------------------------------------------------------------ #

    def _tr_item_text(self, raw: str) -> str:
        if not raw or not getattr(self, 'auto_translate', True) or not self.translate_items:
            return raw
        store = self._get_store() if hasattr(self, '_get_store') else None
        if store is None or not getattr(store, 'has_translations', True):
            return raw
        return store.tr(raw, default=raw)

    def _sync_lead_icon(self, instance, value):
        self._lead_icon.asset = value
        if value and self._lead_icon.parent is None:
            self.add_widget(self._lead_icon, index=len(self.children))
        elif not value and self._lead_icon.parent is not None:
            self.remove_widget(self._lead_icon)

    def _sync_clear_button(self, *a):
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
        self._input.disabled = value
        self._arrow_btn.disabled = value
        self._clear_btn.disabled = value
        self._sync_clear_button()
        self._redraw()

    def _on_prop_text(self, instance, value):
        if self._input.text != value:
            self._syncing_text = True
            try:
                self._input.text = value
            finally:
                self._syncing_text = False
        self._sync_clear_button()

    def _on_input_text(self, instance, value):
        if self.text != value:
            self._applying_tr = True
            try:
                self.text = value
            finally:
                self._applying_tr = False
        self._sync_clear_button()

        if self._syncing_text or self.disabled or self.readonly:
            return

        if self.filter_on_type:
            if self._filter_ev is not None:
                self._filter_ev.cancel()
            self._filter_ev = Clock.schedule_once(
                lambda dt: self._apply_filter_and_open(),
                self.filter_delay,
            )

    def _on_input_focus(self, instance, focused):
        self.focused = focused or (self._popup is not None and self._popup.is_open)
        self._redraw()

        if not focused:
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
        if self.allow_custom_value:
            self.value = self.text if self.text else None
            self.close_menu()
            self.dispatch('on_select', self.value, None)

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
            if q:
                if callable(self.filter_fn):
                    if not self.filter_fn(spec, q):
                        continue
                else:
                    row = self._normalize_item(spec, idx)
                    haystack = f"{row['text']} {row['secondary_text']}".lower()
                    if q not in haystack:
                        continue
                    result.append(row)
                    continue

            result.append(self._normalize_item(spec, idx))

        return result

    def _apply_filter_and_open(self):
        if self.disabled:
            return
        filtered = self._get_filtered_items(self.text)
        self._ensure_popup()
        self._popup.update_items(filtered, self.value)
        if not self._popup.is_open:
            self._popup.open()
            self.focused = True
            self._redraw()
            self.dispatch('on_open')

    # ------------------------------------------------------------------ #
    #  Menu Open / Close / Select
    # ------------------------------------------------------------------ #

    def _ensure_popup(self):
        if self._popup is None:
            self._popup = _ComboBoxPopup(owner=self, theme=self._style_theme)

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
            self.focused = True
            self._redraw()
            self.dispatch('on_open')

    def close_menu(self):
        if self._popup is not None and self._popup.is_open:
            self._popup.close()

    def _on_popup_closed(self):
        self.focused = self._input.focus
        self._redraw()
        self.dispatch('on_close')

    def _on_popup_item_selected(self, item_data: dict):
        val = item_data.get('value')
        text = item_data.get('text', '')

        self._syncing_text = True
        self._applying_tr = True
        try:
            self.value = val
            self.text = text
        finally:
            self._applying_tr = False
            self._syncing_text = False

        self._sync_clear_button()
        self.close_menu()
        self.dispatch('on_select', val, item_data.get('_raw', item_data))

    def clear(self):
        """Clear current text and value."""
        self._syncing_text = True
        self._applying_tr = True
        try:
            self.value = None
            self.text = ''
        finally:
            self._applying_tr = False
            self._syncing_text = False
        self._sync_clear_button()
        if self._popup is not None and self._popup.is_open:
            self._popup.update_items(self._get_filtered_items(''), None)
        self.dispatch('on_select', None, None)

    def _rebuild_from_value(self):
        target_text = ''
        if self.value is not None:
            for idx, spec in enumerate(self.items):
                row = self._normalize_item(spec, idx)
                if row['value'] == self.value:
                    target_text = row['text']
                    break
        elif self.allow_custom_value and self.text:
            return

        self._syncing_text = True
        self._applying_tr = True
        try:
            self.text = target_text
        finally:
            self._applying_tr = False
            self._syncing_text = False
        self._sync_clear_button()

    def retranslate_ui(self) -> None:
        """Called automatically by LocalizationMixin when active language changes."""
        if self.value is not None:
            self._rebuild_from_value()
        if self._popup is not None:
            self._popup._empty_label.auto_translate = self.auto_translate
            self._popup._empty_label.text = self.empty_text
            if self._popup.is_open:
                self.close_menu()

    def on_value(self, instance, value):
        if not self._syncing_text:
            self._rebuild_from_value()

    def on_items(self, instance, value):
        if self.value is not None:
            self._rebuild_from_value()

    def on_parent(self, instance, parent):
        if parent is None:
            if self._filter_ev is not None:
                self._filter_ev.cancel()
            self.close_menu()

    def on_select(self, value, item):
        pass

    def on_open(self):
        pass

    def on_close(self):
        pass


Factory.register('StyledComboBox', cls=StyledComboBox)
