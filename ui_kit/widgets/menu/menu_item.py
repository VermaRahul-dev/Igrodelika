"""
StyledMenuItem — one row in a StyledMenu.

Inherits StyledListItem (icon, secondary_text, ripple, hover, auto_size).
Adds:
    shortcut    : str  — right-aligned hint ("Ctrl+S"), drawn on the row
    is_action   : bool — click fires callback + closes menu tree
    has_submenu : bool — click opens a child menu beside this item
    submenu_data: list — parsed entry specs for the child menu

Layout: [icon] [text_col] [shortcut] [arrow]

Menu items are NOT selectable.

Sizing
------
minimum_width() measures the row on a single line using Kivy's own
texture_update() (same font, same metrics as the rendered Label).
StyledMenu._update_width uses it to pick the widest row, so the menu is
exactly as wide as the longest item — no hardcoded font metrics.

_on_size_changed feeds text_size from _text_col.width (BoxLayout already
accounted for icon, shortcut, arrow and all spacings).
"""
from __future__ import annotations

from kivy.metrics import dp
from kivy.properties import (
    BooleanProperty,
    ListProperty,
    StringProperty,
)
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label

from ..styled_icon import StyledIcon
from ..list.styled_list_item import StyledListItem


class StyledMenuItem(StyledListItem):
    """A menu row: text + optional icon, shortcut, submenu arrow."""

    shortcut = StringProperty('')
    is_action = BooleanProperty(True)
    has_submenu = BooleanProperty(False)
    submenu_data = ListProperty([])

    def __init__(self, theme=None, **kwargs):
        kwargs.setdefault('style', 'menu-item')
        kwargs.setdefault('selectable', False)
        kwargs.setdefault('auto_select_on_click', False)
        super().__init__(theme=theme, **kwargs)

    # ------------------------------------------------------------------ #
    #  Natural single-line width (measured by Kivy itself)
    # ------------------------------------------------------------------ #

    def minimum_width(self) -> float:
        """Width this row needs on one line, measured via texture_update."""
        if self._primary is None:
            return dp(160)

        # Temporarily detach _resize_label so the transient text_size
        # doesn't trigger a height recalc during measurement.
        try:
            self._primary.unbind(texture_size=self._resize_label)
        except Exception:
            pass

        old_ts = self._primary.text_size
        self._primary.text_size = (None, None)
        self._primary.texture_update()
        text_w = self._primary.texture_size[0]
        self._primary.text_size = old_ts
        self._primary.bind(texture_size=self._resize_label)

        sc_w = 0
        if getattr(self, '_shortcut_label', None) is not None and self.shortcut:
            old_sc = self._shortcut_label.text_size
            self._shortcut_label.text_size = (None, None)
            self._shortcut_label.texture_update()
            sc_w = self._shortcut_label.texture_size[0] + dp(8)
            self._shortcut_label.text_size = old_sc

        icon_w = (self.icon_size + self.spacing) if self.icon else 0
        arrow_w = dp(16) if self.has_submenu else 0
        l, t, r, b = self.padding

        # BoxLayout always has 4 children (icon, text_col, shortcut, arrow),
        # so 3 gaps of spacing regardless of zero widths.
        spacing_total = self.spacing * 3

        return text_w + icon_w + sc_w + arrow_w + l + r + spacing_total + dp(12)

    # ------------------------------------------------------------------ #
    #  text_size from the real _text_col.width (BoxLayout already did the math)
    # ------------------------------------------------------------------ #

    def _on_size_changed(self, *a):
        if self._text_col is None:
            return
        w = max(0, self._text_col.width)
        if self._primary is not None:
            self._primary.text_size = (w, None)
        if self._secondary is not None:
            self._secondary.text_size = (w, None)

    # ------------------------------------------------------------------ #
    #  Layout
    # ------------------------------------------------------------------ #

    def _build_children(self):
        self.orientation = 'horizontal'

        self._icon_widget = StyledIcon(
            icon_size=self.icon_size,
            opacity=0,
            pos_hint={'center_y': 0.5},
            size_hint=(None, None),
        )
        self._icon_widget.width = 0
        self._icon_widget.height = 0

        self._text_col = BoxLayout(
            orientation='vertical',
            size_hint=(1, 1),
            spacing=0,
        )

        self._primary = Label(
            text=self.text,
            halign='left',
            valign='middle',
            size_hint=(1, 1),
            text_size=(None, None),
        )
        self._secondary = Label(
            text=self.secondary_text,
            halign='left',
            valign='middle',
            size_hint=(1, None),
            height=0,
            text_size=(None, None),
            opacity=0,
        )

        self._text_col.add_widget(self._primary)
        self._text_col.add_widget(self._secondary)

        self.add_widget(self._icon_widget)
        self.add_widget(self._text_col)

        # shortcut hint (right-aligned, muted)
        self._shortcut_label = Label(
            text=self.shortcut,
            halign='right',
            valign='middle',
            size_hint=(None, 1),
            width=0,
            opacity=0,
            font_size=12,
            color=(0.5, 0.5, 0.5, 1),
        )
        self.add_widget(self._shortcut_label)

        # submenu arrow
        self._arrow = Label(
            text='›',
            font_size=18,
            halign='center',
            valign='middle',
            size_hint=(None, 1),
            width=dp(16) if self.has_submenu else 0,
            opacity=1 if self.has_submenu else 0,
        )
        self.add_widget(self._arrow)

        # own size change handling (replaces parent's _resize_text_col)
        self._text_col.bind(width=self._on_size_changed)
        self.bind(size=self._on_size_changed)

        # other bindings
        self._primary.bind(texture_size=self._resize_label)
        self._secondary.bind(texture_size=self._resize_label)

        self.bind(has_submenu=self._on_has_submenu)
        self.bind(shortcut=self._on_shortcut_changed)
        self._on_shortcut_changed()

    def _on_shortcut_changed(self, *a):
        if getattr(self, '_shortcut_label', None) is None:
            return
        text = self.shortcut or ''
        self._shortcut_label.text = text
        if text:
            # measure the shortcut label itself
            old_ts = self._shortcut_label.text_size
            self._shortcut_label.text_size = (None, None)
            self._shortcut_label.texture_update()
            w = self._shortcut_label.texture_size[0] + dp(8)
            self._shortcut_label.text_size = old_ts
            self._shortcut_label.width = w
            self._shortcut_label.opacity = 1
        else:
            self._shortcut_label.width = 0
            self._shortcut_label.opacity = 0

    def _on_has_submenu(self, *a):
        if getattr(self, '_arrow', None) is None:
            return
        self._arrow.width = dp(16) if self.has_submenu else 0
        self._arrow.opacity = 1 if self.has_submenu else 0

    def _apply_content_color(self):
        super()._apply_content_color()
        c = self._state_content_color()
        if getattr(self, '_arrow', None) is not None:
            self._arrow.color = c
        if getattr(self, '_shortcut_label', None) is not None:
            self._shortcut_label.color = (c[0], c[1], c[2], c[3] * 0.6)

    # --- compact height for menu rows (32dp min instead of 48dp) ---
    def _measure_content(self):
        th1 = self._primary.texture_size[1] if self._primary else 0
        th2 = (self._secondary.texture_size[1]
               if (self._secondary and self.secondary_text) else 0)
        if th1 == 0:
            th1 = 18
        text_h = th1 + th2
        icon_h = self.icon_size if self.icon else 0
        content_h = max(icon_h, text_h)
        l, t, r, b = self.padding
        return (0, max(dp(32), content_h + t + b))


from kivy.factory import Factory
Factory.register('StyledMenuItem', cls=StyledMenuItem)