"""
StyledDropdown — clickable M3 field that opens a themed StyledMenu of options.

Inherits from StyledButton:
- state layers / backgrounds / borders (StyledWidgetMixin),
- content colour per state (_state_content_color),
- hover / ripple (track_hover, allow_ripple),
- auto sizing (AutoSizeMixin),
- leading icon (`icon`) and primary label (`_label`).

This class adds:
- placeholder (`hint_text`, `hint_color`) and trailing arrow (`trailing_icon`);
- opening/closing a themed `StyledMenu` via `open_at()`;
- `value`-driven selection logic (`value` is the single source of truth;
  `text` is derived from `items` unless `value is None`) and callbacks.
"""
from __future__ import annotations

from kivy.clock import Clock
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
)

from .menu.menu import StyledMenu
from .styled_button import StyledButton
from .styled_icon import StyledIcon


class StyledDropdown(StyledButton):
    """Clickable M3 field that opens a themed StyledMenu of options."""

    # --- field-specific properties ---
    hint_text = StringProperty('')
    hint_color = ColorProperty([0, 0, 0, 0.6])
    trailing_icon = StringProperty('')

    # --- data / selection ---
    items = ListProperty([])          # list[str | tuple | dict]
    value = ObjectProperty(None, allownone=True)
    value_key = StringProperty('value')
    text_key = StringProperty('text')
    show_check_icon = BooleanProperty(False)
    check_icon = StringProperty('')

    # --- menu ---
    menu_style = StringProperty('menu')
    menu_max_height = NumericProperty(dp(320))
    menu_max_width = NumericProperty(dp(600))
    menu_width_mode = OptionProperty(
        'field', options=('field', 'auto', 'fixed')
    )
    menu_fixed_width = NumericProperty(dp(220))
    menu_modal = BooleanProperty(False)

    __events__ = ('on_select', 'on_open', 'on_close')

    def __init__(self, theme=None, **kwargs):
        kwargs.setdefault('style', 'dropdown')
        kwargs.setdefault('font_size', sp(16))
        kwargs.setdefault('icon_size', dp(24))
        kwargs.setdefault('padding', [dp(16), dp(8), dp(16), dp(8)])
        kwargs.setdefault('spacing', dp(8))

        self._trail_icon: StyledIcon | None = None
        self._menu: StyledMenu | None = None
        self._syncing_value = False
        self._layout_trigger = Clock.create_trigger(self._actual_layout, -1)

        super().__init__(theme=theme, **kwargs)

        self._label.halign = 'left'
        self._label.shorten = True
        self._label.shorten_from = 'right'

        self._sync_trail_icon()
        if self.value is not None:
            self._rebuild_from_value()
        self._sync_text()
        self._apply_content_color()

        self.bind(
            hint_text=self._sync_text,
            hint_color=self._apply_content_color,
            trailing_icon=self._sync_trail_icon,
            icon_size=self._sync_trail_size,
        )
        self._layout_trigger()

    # ------------------------------------------------------------------ #
    #  Content & Hint Color
    # ------------------------------------------------------------------ #

    def _has_value(self) -> bool:
        return self.value is not None or bool(self.text)

    def _apply_content_color(self, *a):
        super()._apply_content_color()
        c = self._state_content_color()
        if self._label is not None:
            if self._has_value() or self.disabled:
                self._label.color = c
            else:
                self._label.color = tuple(self.hint_color)
        if self._trail_icon is not None:
            self._trail_icon.icon_color = c

    

    def _on_text(self, instance, value):
        self._sync_text()

    def _sync_text(self, *a):
        if self._label is None:
            return
        self._label.text = self.text if self._has_value() else self.hint_text
        self._apply_content_color()
        self._trigger_layout()

    def _sync_trail_icon(self, *a):
        if not self.trailing_icon:
            if self._trail_icon is not None:
                self.remove_widget(self._trail_icon)
                self._trail_icon = None
        elif self._trail_icon is None:
            self._trail_icon = StyledIcon(
                asset=self.trailing_icon,
                icon_size=self.icon_size,
                icon_color=self._state_content_color(),
            )
            self.add_widget(self._trail_icon)
        else:
            self._trail_icon.asset = self.trailing_icon
        self._sync_trail_size()

    def _sync_trail_size(self, *a):
        if self._trail_icon is not None:
            self._trail_icon.size = (self.icon_size, self.icon_size)
            self._trail_icon.icon_size = self.icon_size
        self._trigger_layout()

    # ------------------------------------------------------------------ #
    #  Layout & AutoSizeMixin
    # ------------------------------------------------------------------ #

    def _trigger_layout(self, *a):
        self._layout_trigger()

    def _actual_layout(self, *a):
        l, t, r, b = self.padding
        inner_x = self.x + l
        inner_y = self.y + b
        inner_w = max(0, self.width - l - r)
        inner_h = max(0, self.height - t - b)

        lead_w = self.icon_size if self._icon is not None else 0
        trail_w = self.icon_size if self._trail_icon is not None else 0
        gap_l = self.spacing if self._icon is not None else 0
        gap_r = self.spacing if self._trail_icon is not None else 0

        text_x = inner_x + lead_w + gap_l
        text_w = max(0, inner_w - lead_w - trail_w - gap_l - gap_r)

        self._label.size = (text_w, inner_h)
        self._label.pos = (text_x, inner_y)
        self._label.text_size = (None if self.auto_size else text_w, inner_h)

        if self._icon is not None:
            self._icon.pos = (
                inner_x,
                inner_y + (inner_h - self.icon_size) / 2,
            )
        if self._trail_icon is not None:
            self._trail_icon.pos = (
                inner_x + inner_w - trail_w,
                inner_y + (inner_h - self.icon_size) / 2,
            )

        self._redraw()

    def _measure_content(self):
        tw, th = self._label.texture_size
        lead = self.icon_size if self._icon is not None else 0
        trail = self.icon_size if self._trail_icon is not None else 0
        gap_l = self.spacing if self._icon is not None else 0
        gap_r = self.spacing if self._trail_icon is not None else 0
        icon_h = (
            self.icon_size
            if (self._icon is not None or self._trail_icon is not None)
            else 0
        )
        l, t, r, b = self.padding
        return (
            lead + gap_l + tw + gap_r + trail + l + r,
            max(th, icon_h) + t + b,
        )

    def _subscribe_content(self):
        super()._subscribe_content()
        self.bind(
            hint_text=self._on_content_changed,
            trailing_icon=self._on_content_changed,
        )

    def _unsubscribe_content(self):
        super()._unsubscribe_content()
        self.unbind(
            hint_text=self._on_content_changed,
            trailing_icon=self._on_content_changed,
        )

    # ------------------------------------------------------------------ #
    #  Menu via StyledMenu
    # ------------------------------------------------------------------ #

    def on_release(self):
        super().on_release()
        if not self.disabled:
            self.toggle_menu()

    def toggle_menu(self):
        if self._menu is not None and self._menu.is_open:
            self.close_menu()
        else:
            self.open_menu()

    def open_menu(self):
        if self.disabled or not self.items:
            return
        if self._menu is not None and self._menu.is_open:
            return

        exact_w = None
        min_w = None
        if self.menu_width_mode == 'field':
            exact_w = self.width
        elif self.menu_width_mode == 'fixed':
            exact_w = self.menu_fixed_width
        else:
            min_w = max(self.width, dp(160))

        menu = StyledMenu(
            theme=self._style_theme,
            style=self.menu_style,
            modal=self.menu_modal,
            max_height=self.menu_max_height,
            max_width=self.menu_max_width,
            data={'items': self._build_menu_entries()},
        )
        menu.on_item_click = self._on_menu_item_click
        menu.on_close = self._on_menu_closed

        self._menu = menu
        self.focused = True
        self._on_state_changed()

        menu.open_at(self, exact_width=exact_w, min_width=min_w)
        self.dispatch('on_open')

    def close_menu(self):
        if self._menu is not None:
            self._menu.close_all()

    def _on_menu_closed(self, *a):
        self._menu = None
        self.focused = False
        self._on_state_changed()
        self.dispatch('on_close')

    def _build_menu_entries(self) -> list[dict]:
        entries = []
        for spec in self.items:
            if isinstance(spec, dict) and spec.get('kind') in ('separator', 'section'):
                entry = dict(spec)
                if entry.get('text'):
                    entry['text'] = self._tr_item_text(str(entry['text']))
                entries.append(entry)
                continue

            text, val = self._normalize_item(spec)
            is_selected = self.value is not None and val == self.value
            entry = {
                'text': self._tr_item_text(text),
                'value': val,
                'selected': is_selected,
            }
            if isinstance(spec, dict):
                for k, v in spec.items():
                    if k not in (self.text_key, self.value_key):
                        entry[k] = v

            if self.show_check_icon and is_selected and self.check_icon:
                entry['icon'] = self.check_icon

            entries.append(entry)
        return entries

    def _normalize_item(self, spec):
        if isinstance(spec, str):
            return spec, spec
        if isinstance(spec, (tuple, list)):
            return (str(spec[0]), spec[0]) if len(spec) == 1 else (str(spec[0]), spec[1])
        if isinstance(spec, dict):
            return (
                str(spec.get(self.text_key, '')),
                spec.get(self.value_key, spec.get(self.text_key)),
            )
        return str(spec), spec

    def _on_menu_item_click(self, item, path, menu):
        if menu is not self._menu:
            return
        val = getattr(item, 'value', None)
        self.value = val
        self.dispatch('on_select', val, item)

    def _rebuild_from_value(self) -> bool:
        """Sync `text` from `value` (value is the source of truth).
        Returns True if `self.text` actually changed (triggering _on_text).
        """
        raw_target = ''
        if self.value is not None:
            for spec in self.items:
                if isinstance(spec, dict) and spec.get('kind') in ('separator', 'section'):
                    continue
                text, val = self._normalize_item(spec)
                if val == self.value:
                    raw_target = text
                    break

        # Если _raw_text уже совпадает с ключом и текст уже переведён — пропускаем
        if getattr(self, '_raw_text', None) == raw_target and self.text == self._tr_item_text(raw_target):
            return False

        self._syncing_value = True
        try:
            # Передаём сырой ключ: LocalizationMixin сам запомнит его в _raw_text и переведёт
            self.text = raw_target
        finally:
            self._syncing_value = False
        return True

    def on_value(self, instance, value):
        changed = self._rebuild_from_value()
        if not changed:
            self._sync_text()

    def on_items(self, instance, value):
        if self.value is not None:
            changed = self._rebuild_from_value()
            if not changed:
                self._sync_text()

    def on_parent(self, instance, parent):
        super().on_parent(instance, parent)
        if parent is None:
            self.close_menu()
            self._layout_trigger.cancel()


    def on_select(self, value, item):
        pass

    def on_open(self):
        pass

    def on_close(self):
        pass

    #-----------------------------------------------------------------------
    # Translation
    #-----------------------------------------------------------------------
    def _tr_item_text(self, raw: str) -> str:
        if not raw or not getattr(self, 'auto_translate', True):
            return raw
        store = self._get_store() if hasattr(self, '_get_store') else None
        if store is None or not getattr(store, 'has_translations', True):
            return raw
        return store.tr(raw, default=raw)

    def retranslate_ui(self) -> None:
        """Called automatically by LocalizationMixin when app language changes."""
        self._sync_text()
        if self._menu is not None and self._menu.is_open:
            self.close_menu()

Factory.register('StyledDropdown', cls=StyledDropdown)
