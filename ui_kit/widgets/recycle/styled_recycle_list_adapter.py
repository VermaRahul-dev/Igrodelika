# ui/widgets/recycle/styled_recycle_list_adapter.py
from __future__ import annotations

from typing import Any, Callable, Optional

from kivy.metrics import dp
from kivy.properties import (
    BooleanProperty,
    NumericProperty,
    ObjectProperty,
    OptionProperty,
    StringProperty,
)
from asset_kit.screen_metrics import resolve_metric
from ui_kit.widgets.list import StyledListItem, StyledSection
from .styled_recycle_adapter import StyledRecycleAdapter
from ui_kit.widgets.styled_divider import StyledDivider

class StyledRecycleListAdapter(StyledRecycleAdapter):
    """Adapter for StyledRecycleView that emulates StyledList behaviour.

    Supports two modes:
    1. Standalone — the adapter stores selection itself (like StyledList).
    2. External `selection_state` — state (current / selected) lives outside
       (e.g. in a ViewModel or SelectionState). The adapter only reads from
       it and delegates clicks/selection via callbacks.

    Item format
    -----------
    `items` is a list of dicts. Each dict describes one row and is passed
    to `bind_view` / `_default_item_binder` (or a custom `item_binder`).
    Supported keys for the default binder:

        {'type': 'item',                    # 'item' | 'section' | 'divider'
         'text': 'Name',                    # primary text
         'secondary_text': 'Description',   # optional secondary text
         'icon': 'folder',                  # MDI glyph name or PNG path
         'value': 42,                       # unique identifier (for selection)
         'item_id': 'item-42',              # stable id (default: value)
         'selectable': True,                # can be selected
         'auto_select_on_click': True}      # click selects it

        {'type': 'section', 'text': 'Group', 'icon': 'folder-outline'}
        {'type': 'divider'}

    All keys except 'text' (or 'type') are optional; the default binder
    fills in sensible defaults.

    Required view contract (when using a custom factory)
    ----------------------------------------------------
    1. Selection support — the view must define:
       - `value` (ObjectProperty): unique identifier.
       - `selected` (BooleanProperty): selection state.
       - `selectable` (BooleanProperty): whether it can be selected.
       - `auto_select_on_click` (BooleanProperty): whether a click selects it.
    2. Click support — the view must inherit `ButtonBehavior` and emit
       `on_release` so `on_click_item` / `on_click_index` fire.
    3. Height — the view should use `size_hint=(None, None)`; the adapter's
       `estimate_height` must return a reasonable estimate (or the view's
       own `auto_size_y` will correct it after the first layout pass).
    """

    # --- settings mirroring StyledList ---
    selection_mode = OptionProperty(
        'none',
        options=('single', 'single-toggle', 'multiple', 'none'),
    )
    selection = ObjectProperty([], allownone=True)

    on_click_item = ObjectProperty(None, allownone=True)
    on_click_index = ObjectProperty(None, allownone=True)
    on_section_click = ObjectProperty(None, allownone=True)
    on_select_state_changed = ObjectProperty(None, allownone=True)
    on_change_selection = ObjectProperty(None, allownone=True)

    # --- External state (optional) ---
    selection_state = ObjectProperty(None, allownone=True)

    # --- style settings forwarded to StyledListItem ---
    item_style = StringProperty('')
    section_style = StringProperty('')
    separator_inset = NumericProperty(0)
    show_separator = BooleanProperty(False)

    def __init__(
        self,
        items: list[dict] | None = None,
        *,
        selection_mode: str = 'none',
        selection_state: Any = None,
        on_click_item: Optional[Callable[[StyledListItem], None]] = None,
        on_click_index: Optional[Callable[[int, Any, StyledListItem], None]] = None,
        on_section_click: Optional[Callable[[StyledSection], None]] = None,
        on_select_state_changed: Optional[Callable[[StyledListItem, bool], None]] = None,
        on_change_selection: Optional[Callable[[list[Any]], None]] = None,
        item_style: str = '',
        section_style: str = 'list-section',
        separator_inset: float = 0,
        show_separator: bool = False,
        auto_translate: bool = True,
        item_factory: Optional[Callable[[], Any]] = None,
        item_binder: Optional[Callable[[Any, int, dict], None]] = None,
    ):
        super().__init__(items)
        self.selection_mode = selection_mode
        self.selection_state = selection_state
        self.on_click_item = on_click_item
        self.on_click_index = on_click_index
        self.on_section_click = on_section_click
        self.on_select_state_changed = on_select_state_changed
        self.on_change_selection = on_change_selection
        self.item_style = item_style
        self.section_style = section_style
        self.separator_inset = resolve_metric(separator_inset, default_unit='dp')
        self.show_separator = show_separator
        self.auto_translate = bool(auto_translate)
        self._custom_item_factory = item_factory
        self._custom_item_binder = item_binder

        self._last_current = -1
        self._last_selected = set()

        if self.selection_state is not None:
            self._bind_selection_state()

    # ------------------------------------------------------------------ #
    #  selection_state
    # ------------------------------------------------------------------ #

    def _bind_selection_state(self) -> None:
        """Подписываемся на изменения current / selected и обновляем view."""
        try:
            self.selection_state.bind(
                current=self._on_selection_state_changed,
                selected=self._on_selection_state_changed,
            )
        except Exception:
            pass

    # def _on_selection_state_changed(self, *a) -> None:
    #     # Пересобираем видимые view: selected / active могут поменяться
    #     if self._rv is not None:
    #         self._rv.notify_data_changed()
    #     else:
    #         self.notify_data_changed()

    def _on_selection_state_changed(self, *a) -> None:
        """Точечно обновляет view для изменившихся индексов.

        Не вызывает notify_data_changed (который сбрасывает _active и может
        дёрнуть scroll_y). Обновляет только:
        - старый current (снять activated)
        - новый current (поставить activated)
        - изменившиеся selected (по разнице)
        """
        if self._rv is None:
            self.notify_data_changed()
            return

        # --- current: старый и новый ---
        old_current = getattr(self, '_last_current', -1)
        new_current = self.selection_state.current
        if old_current != new_current:
            if 0 <= old_current < len(self.items):
                self._rv.notify_item_changed(old_current)
            if 0 <= new_current < len(self.items):
                self._rv.notify_item_changed(new_current)
            self._last_current = new_current

        # --- selected: разница ---
        old_selected = getattr(self, '_last_selected', set())
        new_selected = set(self.selection_state.selected or [])
        changed = (old_selected - new_selected) | (new_selected - old_selected)
        for idx in changed:
            if 0 <= idx < len(self.items):
                self._rv.notify_item_changed(idx)
        self._last_selected = new_selected

    def _is_selected(self, index: int, item: dict) -> bool:
        """Returns True if the item at `index` is selected."""
        if self.selection_state is not None:
            return index in (self.selection_state.selected or [])
        # fallback: по value
        value = item.get('value')
        return value in (self.selection or [])

    def _is_current(self, index: int) -> bool:
        """Returns True if the item at `index` is the current (focused) item."""
        if self.selection_state is not None:
            return index == self.selection_state.current
        return False

    # ------------------------------------------------------------------ #
    #  Geometry
    # ------------------------------------------------------------------ #

    def get_view_type(self, index: int, item: Any) -> str:
        if isinstance(item, dict):
            return item.get('type', 'item')
        return 'item'

    def estimate_height(self, index: int, item: Any, view_type: str) -> float:
        if view_type == 'section':
            return dp(36)
        if view_type == 'divider':
            return dp(1)

        text = item.get('text', '') if isinstance(item, dict) else ''
        secondary = item.get('secondary_text', '') if isinstance(item, dict) else ''
        has_icon = bool(item.get('icon', '')) if isinstance(item, dict) else False

        lines_primary = max(1, (len(text) + 24) // 25)
        lines_secondary = 1 if secondary else 0

        text_h = dp(20) * lines_primary + (dp(16) * lines_secondary if secondary else 0)
        content_h = max(text_h, dp(24) if has_icon else 0)
        return max(dp(48), content_h + dp(16))

    # ------------------------------------------------------------------ #
    #  View factory
    # ------------------------------------------------------------------ #

    def _default_item_factory(self) -> StyledListItem:
        item = StyledListItem(
            style=self.item_style,
            size_hint=(None, None),
            auto_size_y=True,
            show_separator=self.show_separator,
            separator_inset=self.separator_inset,
        )
        if not any(item.padding):
            item.padding = [dp(16), dp(8), dp(16), dp(8)]
        return item

    def create_view(self, view_type: str):
        if view_type == 'section':
            sec = StyledSection(
                style=self.section_style,
                size_hint=(None, None),
                height=dp(36),
                allow_folding=False,
            )
            if not any(sec.padding):
                sec.padding = [dp(16), dp(8), dp(16), dp(8)]
            return sec

        if view_type == 'divider':
            try:
                
                div = StyledDivider(
                    orientation='horizontal',
                    size_hint=(None, None),
                    height=dp(1),
                    inset_left=dp(16),
                    inset_right=dp(16),
)
                if not any(div.padding):
                    div.padding = [dp(16), 0, dp(16), 0]
                return div
            except Exception:
                from kivy.uix.widget import Widget
                return Widget(size_hint=(None, None), height=dp(1))

        if self._custom_item_factory:
            return self._custom_item_factory()
        return self._default_item_factory()

    # ------------------------------------------------------------------ #
    #  Binding
    # ------------------------------------------------------------------ #

    def _default_item_binder(self, view: Any, index: int, item: dict) -> None:
        """Default binder for StyledListItem."""
        if hasattr(view, 'tr_args'):
            view.tr_args = dict(item.get('tr_args') or {})
        if hasattr(view, 'tr_count'):
            view.tr_count = item.get('tr_count', None)
        if hasattr(view, 'auto_translate'):
            view.auto_translate = bool(item.get('auto_translate', self.auto_translate))

        view.text = item.get('text', '')
        view.secondary_text = item.get('secondary_text', '')
        view.icon = item.get('icon', '')
        view.value = item.get('value', None)
        view.item_id = str(item.get('item_id', item.get('value', f'item-{index}')))
        view.selectable = bool(item.get('selectable', True))
        view.auto_select_on_click = bool(item.get('auto_select_on_click', True))

        # selected: из selection_state (если есть) или из self.selection
        view.selected = self._is_selected(index, item)

        # active (если у view есть такое свойство)
        if hasattr(view, 'activated'):
            view.activated = self._is_current(index)

    def bind_view(self, view, index: int, item: Any) -> None:
        vtype = item.get('type', 'item') if isinstance(item, dict) else 'item'

        if vtype == 'section':
            if hasattr(view, 'tr_args'):
                view.tr_args = dict(item.get('tr_args') or {})
            if hasattr(view, 'tr_count'):
                view.tr_count = item.get('tr_count', None)
            if hasattr(view, 'auto_translate'):
                view.auto_translate = bool(item.get('auto_translate', self.auto_translate))
            view.text = item.get('text', '')
            view.icon = item.get('icon', '')
            view.allow_folding = False
            self._detach_item_callbacks(view)
            view._recycle_index = index
            if hasattr(view, 'on_release'):
                view.bind(on_release=self._on_section_release)
            return

        if vtype == 'divider':
            return

        self._detach_item_callbacks(view)

        if self._custom_item_binder:
            self._custom_item_binder(view, index, item)
        else:
            self._default_item_binder(view, index, item)

        # Разделители применяем для любого биндера (и стандартного, и кастомного)
        if hasattr(view, 'show_separator'):
            view.show_separator = (
                item.get('show_separator', self.show_separator)
                if isinstance(item, dict)
                else self.show_separator
            )
        if hasattr(view, 'separator_inset'):
            raw_inset = (
                item.get('separator_inset', self.separator_inset)
                if isinstance(item, dict)
                else self.separator_inset
            )
            view.separator_inset = resolve_metric(raw_inset, default_unit='dp')

        if hasattr(view, 'bind') and hasattr(view, 'on_release'):
            view._recycle_index = index
            view.bind(on_release=self._on_item_release)
            if hasattr(view, 'selected'):
                view.bind(selected=self._on_item_selected_changed)

        if hasattr(view, '_on_size_changed'):
            view._on_size_changed()
        if hasattr(view, '_update_size'):
            view._update_size()


    def unbind_view(self, view) -> None:
        super().unbind_view(view)
        self._detach_item_callbacks(view)

    # ------------------------------------------------------------------ #
    #  Internal callbacks
    # ------------------------------------------------------------------ #

    def _detach_item_callbacks(self, view) -> None:
        if not hasattr(view, 'unbind'):
            return

        for event_name, handler_name in (
            ('on_release', '_on_item_release'),
            ('on_release', '_on_section_release'),
            ('selected', '_on_item_selected_changed'),
        ):
            handler = getattr(self, handler_name, None)
            if handler is not None:
                try:
                    view.unbind(**{event_name: handler})
                except Exception:
                    pass


    def _on_item_release(self, item: Any, *a) -> None:
        if getattr(item, 'opacity', 1) < 0.99 or getattr(item, 'height', 0) <= 1:
            return
        try:
            if hasattr(item, '_is_disabled') and item._is_disabled():
                return
        except Exception:
            pass

        idx = getattr(item, '_recycle_index', -1)

        if callable(self.on_click_item):
            self.on_click_item(item)
        if callable(self.on_click_index) and 0 <= idx < len(self.items):
            self.on_click_index(idx, self.items[idx], item)

        # --- ВНЕШНИЙ selection_state: current обновляем всегда ---
        if self.selection_state is not None:
            self.selection_state.current = idx
            if self.selection_mode != 'none':
                if hasattr(self.selection_state, 'toggle'):
                    self.selection_state.toggle(idx)
            return
        # -----------------------------------------------------------

        if self.selection_mode == 'none':
            return
        if not getattr(item, 'selectable', True):
            return
        if not getattr(item, 'auto_select_on_click', True):
            return

        self._select_item(item)

    def _on_section_release(self, section: Any, *a) -> None:
        if callable(self.on_section_click):
            self.on_section_click(section)

    def _on_item_selected_changed(self, item: Any, value: bool) -> None:
        if callable(self.on_select_state_changed):
            self.on_select_state_changed(item, value)

    # ------------------------------------------------------------------ #
    #  Selection (standalone mode, no selection_state)
    # ------------------------------------------------------------------ #

    def _select_item(self, item: Any) -> None:
        mode = self.selection_mode
        if mode == 'none':
            return

        if mode == 'multiple':
            item.selected = not item.selected

        elif mode == 'single':
            if self._rv is not None:
                for _vtype, view, _cb in self._rv._active.values():
                    if getattr(view, 'selected', False) and view is not item:
                        view.selected = False
            item.selected = True

        elif mode == 'single-toggle':
            if item.selected:
                item.selected = False
            else:
                if self._rv is not None:
                    for _vtype, view, _cb in self._rv._active.values():
                        if getattr(view, 'selected', False) and view is not item:
                            view.selected = False
                item.selected = True

        self._sync_selection()

    def _sync_selection(self) -> None:
        if self.selection_state is not None:
            # Во внешнем режиме selection синхронизируется снаружи
            return

        selected_values = []
        if self._rv is not None:
            for _idx, (_vtype, view, _cb) in self._rv._active.items():
                if getattr(view, 'selected', False):
                    selected_values.append(getattr(view, 'value', None))
        else:
            for it in self.items:
                if isinstance(it, dict) and it.get('type', 'item') == 'item':
                    if it.get('_selected', False):
                        selected_values.append(it.get('value'))

        old = list(self.selection) if self.selection else []
        self.selection = selected_values
        if self.selection != old and callable(self.on_change_selection):
            self.on_change_selection(self.selection)

    # ------------------------------------------------------------------ #
    #  Public API
    # ------------------------------------------------------------------ #

    def clear_selection(self) -> None:
        """Clears the current selection."""
        if self.selection_state is not None:
            try:
                self.selection_state.selected = []
            except Exception:
                pass
            return

        if self._rv is not None:
            for _vtype, view, _cb in self._rv._active.values():
                if hasattr(view, 'selected'):
                    view.selected = False
        self.selection = []
        if callable(self.on_change_selection):
            self.on_change_selection(self.selection)

    def select(self, item_id_or_value) -> None:
        """Selects an item by id or value (respects current selection_mode)."""
        for idx, it in enumerate(self.items):
            if not isinstance(it, dict) or it.get('type', 'item') != 'item':
                continue
            item_id = str(it.get('item_id', it.get('value', f'item-{idx}')))
            value = it.get('value', None)
            if item_id == str(item_id_or_value) or value == item_id_or_value:
                if self.selection_state is not None:
                    self.selection_state.current = idx
                    if hasattr(self.selection_state, 'toggle'):
                        self.selection_state.toggle(idx)
                    return
                if self._rv is not None and idx in self._rv._active:
                    _vtype, view, _cb = self._rv._active[idx]
                    if hasattr(view, 'selected'):
                        self._select_item(view)
                        return
                it['_selected'] = True
                self._sync_selection()
                return