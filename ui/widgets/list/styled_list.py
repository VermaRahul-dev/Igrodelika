"""
StyledList — vertical list with StyledListItem, StyledSection, StyledDivider.
Supports: style per item/section, accordion collapse with animation,
auto-separators, single / single-toggle / multiple / none selection modes.
"""
from __future__ import annotations

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.factory import Factory
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ObjectProperty, OptionProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.stencilview import StencilView

from asset_kit.screen_metrics import resolve_metric, resolve_metric_deep
from ...assets.style import Style
from ...mixins.styled_widget_mixin import StyledWidgetMixin
from ..styled_divider import StyledDivider
from .styled_list_item import StyledListItem
from .styled_section import StyledSection


class _AccordionBody(StencilView, BoxLayout):
    """Clipped container for items belonging to a collapsible section.

    When collapsed, only this container's height animates to 0 while StencilView
    cleanly clips child items under the section header without squashing them.
    """

    def __init__(self, spacing=0, **kwargs):
        kwargs.setdefault('orientation', 'vertical')
        kwargs.setdefault('size_hint', (1, None))
        kwargs.setdefault('spacing', spacing)
        kwargs.setdefault('height', 0)
        super().__init__(**kwargs)
        self._locked = False
        self.bind(minimum_height=self._on_min_height)

    def _on_min_height(self, instance, value):
        if not self._locked:
            self.height = value

    def on_touch_down(self, touch):
        if self.height <= 1:
            return False
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if self.height <= 1:
            return False
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if self.height <= 1:
            return False
        return super().on_touch_up(touch)


class StyledList(StyledWidgetMixin, StencilView, BoxLayout):
    """Vertical list with sections, dividers, selection modes."""

    selection_mode = OptionProperty(
        'none',
        options=('single', 'single-toggle', 'multiple', 'none'),
    )
    selection = ObjectProperty([], allownone=True)
    contextual_selection = BooleanProperty(False)
    show_separators = BooleanProperty(False)
    separator_inset = ObjectProperty(0)

    # --- callbacks (Python / KV) ---
    on_click_item = ObjectProperty(None, allownone=True)
    on_select_state_changed = ObjectProperty(None, allownone=True)
    on_change_selection = ObjectProperty(None, allownone=True)
    on_section_collapse = ObjectProperty(None, allownone=True)

    def __init__(self, theme=None, item_factory=None, item_binder=None, **kwargs):
        self._theme_is_explicit = theme is not None
        kwargs.setdefault('style', 'list')
        kwargs.setdefault('orientation', 'vertical')
        kwargs.setdefault('size_hint', (1, None))
        kwargs.setdefault('size_hint_y', None)
        kwargs.setdefault('spacing', 0)
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        self._custom_item_factory = item_factory
        self._custom_item_binder = item_binder

        self._items: list = []
        self._sections: list[StyledSection] = []
        self._current_section_body: _AccordionBody | None = None

        super().__init__(**kwargs)

        self.register_event_type('on_selection_change')

        self.bind(
            size=self._redraw,
            pos=self._redraw,
            spacing=self._on_spacing,
            selection_mode=self._on_selection_mode,
            show_separators=self._on_show_separators,
        )

        self._init_style(theme, explicit)
        Clock.schedule_once(self._update_height, 0)
    # ------------------------------------------------------------------ #
    #  Internal helpers
    # ------------------------------------------------------------------ #

    def _default_item_factory(self) -> StyledListItem:
        return StyledListItem(
            style='list-item',
            theme=self._style_theme,
             auto_translate=self.auto_translate,
        )

    def _default_item_binder(self, item, data: dict) -> None:
        """Дефолтный биндер для StyledListItem."""
        item.text = data.get('text', '')
        item.secondary_text = data.get('secondary_text', '')
        item.icon = data.get('icon', '')
        item.value = data.get('value', None)
        item.selectable = bool(data.get('selectable', True))
        item.auto_select_on_click = bool(data.get('auto_select_on_click', True))
        item.style = data.get('style', 'list-item')

        if 'auto_translate' in data and hasattr(item, 'auto_translate'):
            item.auto_translate = bool(data['auto_translate'])

        if data.get('item_id') is not None:
            item.item_id = data['item_id']
        elif item.value is not None:
            item.item_id = str(item.value)
        else:
            item.item_id = f'item-{len(self._items)}'

    def _schedule_update_height(self, *a):
        """Планирует пересчет высоты при изменении высоты любого элемента."""
        Clock.unschedule(self._update_height)
        Clock.schedule_once(self._update_height, 0)

    # ------------------------------------------------------------------ #
    #  Public API
    # ------------------------------------------------------------------ #
    def add_item(self, text='', **kwargs) -> StyledListItem:
        """Добавляет элемент в список."""
        data = {
            'text': text,
            'secondary_text': kwargs.pop('secondary_text', ''),
            'icon': kwargs.pop('icon', ''),
            'value': kwargs.pop('value', None),
            'item_id': kwargs.pop('item_id', None),
            'selectable': kwargs.pop('selectable', True),
            'auto_select_on_click': kwargs.pop('auto_select_on_click', True),
            'auto_translate': kwargs.pop('auto_translate', self.auto_translate),
            'style': kwargs.pop('style', 'list-item'),
            'theme': kwargs.pop('theme', None),
        }
        tr_args = kwargs.pop('tr_args', None)
        tr_count = kwargs.pop('tr_count', None)

        extra_props = {k: resolve_metric_deep(v) for k, v in kwargs.items()}

        if self._custom_item_factory:
            item = self._custom_item_factory()
        else:
            item = self._default_item_factory()

        if tr_args is not None and hasattr(item, 'tr_args'):
            item.tr_args = tr_args
        if tr_count is not None and hasattr(item, 'tr_count'):
            item.tr_count = tr_count

        payload = {**data, **extra_props}
        if self._custom_item_binder:
            self._custom_item_binder(item, payload)
        else:
            self._default_item_binder(item, data)

        for prop, val in extra_props.items():
            if hasattr(item, 'set_override'):
                item.set_override(prop, val)
            else:
                setattr(item, prop, val)

        self._attach_item(item)
        return item

    def add_section(self, text, *, icon='', style='list-section',
                    theme=None, allow_folding=False,
                    **kwargs) -> StyledSection:
        _theme = theme or self._style_theme
        auto_tr = kwargs.pop('auto_translate', self.auto_translate)
        resolved = Style.resolve_rules(kwargs, _theme) if kwargs else {}

        sec = StyledSection(
            text=text,
            icon=icon,
            style=style,
            theme=_theme,
            allow_folding=allow_folding,
            auto_translate=auto_tr,
            **resolved,
        )
        sec.bind(on_collapse=self._on_section_collapse)
        sec.bind(height=self._schedule_update_height)
        self._sections.append(sec)
        self._items.append(sec)
        self.add_widget(sec)

        # Шторка-контейнер для всех последующих элементов этой секции
        body = _AccordionBody(spacing=self.spacing)
        body.bind(height=self._schedule_update_height)
        sec._body = body
        self._current_section_body = body
        self.add_widget(body)

        Clock.schedule_once(self._update_height, 0)
        return sec

    def add_section_item(self, text='', **kwargs) -> StyledListItem:
        """Add an item visually indented under the previous section."""
        item = self.add_item(text, **kwargs)
        if self._sections and not getattr(item, 'icon', ''):
            if hasattr(item, 'padding'):
                pad = list(item.padding)
                pad[0] = max(pad[0], dp(24))
                if hasattr(item, 'set_override'):
                    item.set_override('padding', pad)
                else:
                    item.padding = pad
        Clock.schedule_once(self._update_height, 0)
        return item

    def add_separator(self, *, inset_left=0, inset_right=0,
                      thickness=1, color=None, image='') -> StyledDivider:
        sep = StyledDivider(
            theme=self._style_theme,
            orientation='horizontal',
            inset_left=resolve_metric(inset_left, default_unit='dp'),
            inset_right=resolve_metric(inset_right, default_unit='dp'),
            thickness=resolve_metric(thickness, default_unit='dp'),
            color=color,
            image=image,
        )
        sep.bind(height=self._schedule_update_height)
        self._items.append(sep)
        target = self._current_section_body if self._current_section_body is not None else self
        target.add_widget(sep)
        Clock.schedule_once(self._update_height, 0)
        return sep

    def add_items(self, items, **item_kwargs) -> list:
        """Bulk-add items from strings or tuples."""
        created = []
        for spec in items:
            if not isinstance(spec, (str, tuple, list, dict)):
                self._attach_item(spec)
                created.append(spec)
                continue

            if isinstance(spec, str):
                kwargs = {'text': spec}
            elif isinstance(spec, (tuple, list)):
                n = len(spec)
                if n == 1:
                    kwargs = {'text': str(spec[0])}
                elif n == 2:
                    kwargs = {'text': str(spec[0]),
                              'secondary_text': str(spec[1])}
                elif n == 3:
                    icon = spec[2]
                    if hasattr(icon, '__fspath__'):
                        icon = str(icon)
                    kwargs = {'text': str(spec[0]),
                              'secondary_text': str(spec[1]),
                              'icon': icon}
                else:
                    raise ValueError(f"Unsupported tuple length {n}: {spec!r}")
            elif isinstance(spec, dict):
                kwargs = dict(spec)
            else:
                raise ValueError(f"Unsupported item spec: {spec!r}")

            merged = {**item_kwargs, **kwargs}
            created.append(self.add_item(**merged))
        return created

    def remove_item(self, item) -> None:
        if item in self._items:
            try:
                item.unbind(height=self._schedule_update_height)
            except Exception:
                pass
            try:
                item.unbind(on_release=self._on_item_release)
            except Exception:
                pass
            try:
                item.unbind(selected=self._on_item_selected_changed)
            except Exception:
                pass

            self._items.remove(item)
            if isinstance(item, StyledSection):
                if item in self._sections:
                    self._sections.remove(item)
                body = getattr(item, '_body', None)
                if body is not None:
                    try:
                        body.unbind(height=self._schedule_update_height)
                    except Exception:
                        pass
                    if self._current_section_body is body:
                        self._current_section_body = None
                    self.remove_widget(body)

            if item.parent is not None:
                item.parent.remove_widget(item)

            self._sync_selection()
            Clock.schedule_once(self._update_height, 0)

    def clear(self) -> None:
        for item in list(self._items):
            try:
                item.unbind(height=self._schedule_update_height)
            except Exception:
                pass
            try:
                item.unbind(on_release=self._on_item_release)
            except Exception:
                pass
            try:
                item.unbind(selected=self._on_item_selected_changed)
            except Exception:
                pass
            if item.parent is not None:
                item.parent.remove_widget(item)

        for sec in list(self._sections):
            body = getattr(sec, '_body', None)
            if body is not None:
                try:
                    body.unbind(height=self._schedule_update_height)
                except Exception:
                    pass
                if body.parent is not None:
                    body.parent.remove_widget(body)

        self._items.clear()
        self._sections.clear()
        self._current_section_body = None
        self.selection = []
        Clock.schedule_once(self._update_height, 0)

    def select(self, item_id_or_value) -> None:
        for item in self._items:
            if getattr(item, 'value', None) == item_id_or_value or \
               getattr(item, 'item_id', None) == str(item_id_or_value):
                self._select_item(item)
                return

    def clear_selection(self) -> None:
        for item in self._items:
            if hasattr(item, 'selected'):
                item.selected = False
        self._sync_selection()
    # ------------------------------------------------------------------ #
    #  Accordion (animated curtain via _AccordionBody)
    # ------------------------------------------------------------------ #

    def _on_section_collapse(self, section, collapsed):
        """Slide section items under/out from the section header."""
        if callable(self.on_section_collapse):
            self.on_section_collapse(section, collapsed)

        body = getattr(section, '_body', None)
        if body is None:
            return

        Animation.cancel_all(body)
        body._locked = True

        if collapsed:
            for child in body.children:
                if hasattr(child, 'hover'):
                    child.hover = False

        target_h = 0 if collapsed else body.minimum_height
        anim = Animation(
            height=target_h,
            duration=0.22,
            t='out_cubic',
        )
        anim.bind(
            on_progress=self._on_accordion_progress,
            on_complete=(
                self._on_accordion_collapse_complete
                if collapsed
                else self._on_accordion_expand_complete
            ),
        )
        anim.start(body)

    def _on_accordion_progress(self, animation, body, progression):
        """Recompute StyledList.height on EVERY animation frame."""
        self._update_height()
        self.do_layout()

    def _on_accordion_collapse_complete(self, animation, body):
        body.height = 0
        self._update_height()
        self.do_layout()

    def _on_accordion_expand_complete(self, animation, body):
        body._locked = False
        body.height = body.minimum_height
        self._update_height()
        self.do_layout()

    # ------------------------------------------------------------------ #
    #  Height
    # ------------------------------------------------------------------ #

    def _update_height(self, *a):
        if not self.children:
            self.height = 0
            return

        h = 0.0
        for child in self.children:
            h += getattr(child, 'height', 0)

        if len(self.children) > 1:
            h += self.spacing * (len(self.children) - 1)

        l, t, r, b = self.padding
        self.height = h + t + b

    # ------------------------------------------------------------------ #
    #  Separator wiring
    # ------------------------------------------------------------------ #

    def _apply_separator_flags(self, item) -> None:
        if hasattr(item, 'show_separator'):
            item.show_separator = self.show_separators
        if hasattr(item, 'separator_inset'):
            item.separator_inset = self.separator_inset

    def _on_show_separators(self, instance, value):
        for item in self._items:
            if hasattr(item, 'show_separator'):
                item.show_separator = value
            if hasattr(item, 'separator_inset'):
                item.separator_inset = self.separator_inset

    def on_separator_inset(self, instance, value):
        resolved = resolve_metric_deep(value)
        for item in self._items:
            if hasattr(item, 'separator_inset'):
                item.separator_inset = resolved

    # ------------------------------------------------------------------ #
    #  Item wiring
    # ------------------------------------------------------------------ #

    def _attach_item(self, item) -> None:
        self._apply_separator_flags(item)
        if hasattr(item, 'bind'):
            try:
                item.bind(on_release=self._on_item_release)
            except Exception:
                pass
            try:
                item.bind(selected=self._on_item_selected_changed)
            except Exception:
                pass
            if self._current_section_body is None:
                try:
                    item.bind(height=self._schedule_update_height)
                except Exception:
                    pass

        self._items.append(item)
        target = self._current_section_body if self._current_section_body is not None else self
        target.add_widget(item)
        Clock.schedule_once(self._update_height, 0)

    def _on_item_release(self, item, *a) -> None:
        if getattr(item, 'opacity', 1) < 0.99:
            return
        if getattr(item, 'height', 0) <= 1:
            return
        if item.parent is not None and getattr(item.parent, 'height', 1) <= 1:
            return
        if hasattr(item, '_is_disabled') and item._is_disabled():
            return

        if callable(self.on_click_item):
            self.on_click_item(item)

        if self.selection_mode == 'none':
            return
        if not getattr(item, 'selectable', True):
            return
        if not getattr(item, 'auto_select_on_click', True):
            return
        self._select_item(item)

    def _on_item_selected_changed(self, item, value) -> None:
        if callable(self.on_select_state_changed):
            self.on_select_state_changed(item, value)

    # ------------------------------------------------------------------ #
    #  Selection
    # ------------------------------------------------------------------ #

    def _select_item(self, item) -> None:
        mode = self.selection_mode
        if mode == 'none':
            return

        if mode == 'multiple':
            item.selected = not item.selected

        elif mode == 'single':
            for other in self._items:
                if hasattr(other, 'selected'):
                    other.selected = (other is item)
            item.selected = True

        elif mode == 'single-toggle':
            if item.selected:
                item.selected = False
            else:
                for other in self._items:
                    if hasattr(other, 'selected'):
                        other.selected = (other is item)
                item.selected = True

        self._sync_selection()

    def _sync_selection(self) -> None:
        old = list(self.selection) if self.selection else []
        self.selection = [
            getattr(it, 'value', None) for it in self._items
            if getattr(it, 'selected', False)
        ]
        if self.selection != old and callable(self.on_change_selection):
            self.on_change_selection(self.selection)
        self.dispatch('on_selection_change')

    def on_selection_change(self, *a) -> None:
        pass

    def _on_selection_mode(self, *a) -> None:
        if self.selection_mode == 'none':
            self.clear_selection()

    def _on_spacing(self, instance, value):
        for sec in self._sections:
            body = getattr(sec, '_body', None)
            if body is not None:
                body.spacing = value
        Clock.schedule_once(self._update_height, 0)


Factory.register('StyledList', cls=StyledList)
