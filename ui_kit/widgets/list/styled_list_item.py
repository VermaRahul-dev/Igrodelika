"""
StyledListItem — one row in a StyledList.
Uses StyledIcon for icons (HiDPI + recolor + theme).
"""
from __future__ import annotations

from kivy.clock import Clock
from kivy.factory import Factory
from kivy.graphics import Color, Line
from kivy.metrics import dp, sp
from kivy.properties import (
    BooleanProperty,
    ColorProperty,
    NumericProperty,
    ObjectProperty,
    StringProperty,
    VariableListProperty,
)
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label

from ...mixins.styled_widget_mixin import StyledWidgetMixin
from ..styled_icon import StyledIcon


class StyledListItem(ButtonBehavior, StyledWidgetMixin, BoxLayout):
    """One row in a StyledList. Selectable, clickable, themed."""

    # M3 touch-target по умолчанию; можно переопределить через min_size_y
    default_min_height = NumericProperty(dp(48))
    text = StringProperty('')
    secondary_text = StringProperty('')
    font_size = NumericProperty(0)
    secondary_font_size = NumericProperty(0)
    icon = StringProperty('')
    color = ColorProperty([0, 0, 0, 1])

    value = ObjectProperty(None, allownone=True)
    item_id = StringProperty('')

    selectable = BooleanProperty(True)
    auto_select_on_click = BooleanProperty(True)

    show_separator = BooleanProperty(False)
    separator_inset = VariableListProperty([0, 0], length=2)

    icon_size = NumericProperty(24)
    spacing = NumericProperty(8)          # между иконкой и text_col
    text_spacing = NumericProperty(4)     # между primary и secondary

    def on_touch_down(self, touch):
        if self.opacity <= 0.01 or self.height <= 1:
            return False
        return super().on_touch_down(touch)

    def on_touch_up(self, touch):
        if self.opacity <= 0.01 or self.height <= 1:
            return False
        return super().on_touch_up(touch)

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        kwargs.setdefault('style', 'list-item')
        kwargs.setdefault('size_hint_y', None)
        kwargs.setdefault('auto_size_y', True)
        kwargs.setdefault('track_hover', True)
        kwargs.setdefault('allow_ripple', True)
        kwargs.setdefault('icon_size', dp(24))
        kwargs.setdefault('spacing', dp(8))
        kwargs.setdefault('text_spacing', dp(4))
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        self._icon_widget = None
        self._primary = None
        self._secondary = None
        self._text_col = None
        self._raw_secondary_text = kwargs.get('secondary_text', '')
        

        super().__init__(**kwargs)

        if not self.font_size:
            self.font_size = sp(16)
        if not self.secondary_font_size:
            self.secondary_font_size = sp(14)

        self._build_children()
        self._sync_all()

        self._bind_content()
        self.activate_auto_size()

        self._init_style(theme, explicit)

        self.bind(
            text=self._on_primary_text,
            secondary_text=self._on_secondary_text,
            icon=self._sync_icon,
            icon_size=self._sync_icon_size,
            selectable=self._on_selectable,
            size=self._on_size_changed,
            show_separator=self._redraw,
            separator_inset=self._redraw,
            text_spacing=self._on_text_spacing_changed,
            font_size=self._on_font_size_changed,
            secondary_font_size=self._on_secondary_font_size_changed,
        )

        Clock.schedule_once(self._sync_all, 0)

    # ------------------------------------------------------------------ #
    #  Build children
    # ------------------------------------------------------------------ #

    def _build_children(self):
        self.orientation = 'horizontal'

        # 1. Иконка (слева)
        self._icon_widget = StyledIcon(
            icon_size=self.icon_size,
            pos_hint={'center_y': 0.5},
            size_hint=(None, None),
        )
        self._icon_widget.width = 0
        self._icon_widget.height = 0

        # 2. Текстовая колонка (справа)
        self._text_col = BoxLayout(
            orientation='vertical',
            size_hint=(1, None),
            pos_hint={'center_y': 0.5},
            spacing=0,
            height=20,
        )

        self._primary = Label(
            text=self.text,
            font_size=self.font_size,
            halign='left',
            valign='middle',
            size_hint=(1, None),
            height=dp(20),
            text_size=(None, None),
        )
        self._secondary = Label(
            text=self.secondary_text,
            font_size=self.secondary_font_size,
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

        self._primary.bind(texture_size=self._resize_label)
        self._secondary.bind(texture_size=self._resize_label)
        self._text_col.bind(children=self._resize_text_col)

    # ------------------------------------------------------------------ #
    #  Resize
    # ------------------------------------------------------------------ #

    def _resize_label(self, label, texture_size):
        if label is self._primary:
            label.height = max(texture_size[1], dp(20))
        elif label is self._secondary:
            if self.secondary_text:
                label.height = max(texture_size[1], dp(16))
                label.opacity = 1
            else:
                label.height = 0
                label.opacity = 0
        self._resize_text_col()


    def _resize_text_col(self, *a):
        if self._text_col is None:
            return

        w = self._text_col.width
        has_sec = bool(self.secondary_text)
        sp = self.text_spacing if has_sec else 0

        self._text_col.spacing = sp
        th1 = self._primary.height if self._primary else 20
        th2 = self._secondary.height if (self._secondary and has_sec) else 0
        self._text_col.height = max(th1 + th2 + sp, 20)

        if self._primary:
            self._primary.text_size = (w, None)
        if self._secondary:
            self._secondary.text_size = (w, None)

        self._sync_icon_size()

    def _on_text_spacing_changed(self, *a):
        self._resize_text_col()

    def _sync_icon_size(self, *a):
        if self._icon_widget is not None:
            self._icon_widget.icon_size = self.icon_size
            self._on_size_changed()
    # ------------------------------------------------------------------ #
    #  Sync content
    # ------------------------------------------------------------------ #

    def _on_primary_text(self, instance, value):
        if self._primary is not None:
            self._primary.text = value
            if value:
                self._primary.texture_update()

    def _on_secondary_text(self, instance, value):
        if self._secondary is not None:
            self._secondary.text = value
            self._secondary.opacity = 1 if value else 0
            if value:
                self._secondary.texture_update()
            else:
                self._secondary.height = 0
    

    def on_color(self, instance, value):
        self._apply_content_color()

    def _sync_icon(self, *a):
        if self._icon_widget is None:
            return
        if not hasattr(self, '_base_spacing'):
            self._base_spacing = self.spacing

        if self.icon:
            s = self.icon_size
            self.spacing = self._base_spacing
            self._icon_widget.size = (s, s)
            self._icon_widget.icon_size = s
            self._icon_widget.asset = self.icon
            self._icon_widget.opacity = 1
        else:
            self.spacing = 0
            self._icon_widget.asset = ''
            self._icon_widget.opacity = 0
            self._icon_widget.size = (0, 0)

        self._on_size_changed()

    def _sync_all(self, *a):
        self._on_primary_text(None, self.text)
        self._on_secondary_text(None, self.secondary_text)
        self._sync_icon()
        self._sync_icon_size()

    # ------------------------------------------------------------------ #
    #  Size / layout
    # ------------------------------------------------------------------ #

    def _on_selectable(self, instance, value):
        if not value:
            self.selected = False

    def _on_size_changed(self, *a):
        if self._text_col is not None:
            w = max(
                0, self.width
                - (self.icon_size if self.icon else 0)
                - self.spacing
                - self.padding[0] - self.padding[2],
            )
            self._text_col.width = w
            if self._primary:
                self._primary.text_size = (w, None)
            if self._secondary:
                self._secondary.text_size = (w, None)

    # ------------------------------------------------------------------ #
    #  Content colour / separator
    # ------------------------------------------------------------------ #

    def _apply_content_color(self):
        c = self._state_content_color()
        if self._primary is not None:
            self._primary.color = c
            self._primary.disabled_color = c
        if self._secondary is not None:
            self._secondary.color = (c[0], c[1], c[2], c[3] * 0.72)
            self._secondary.disabled_color = self._secondary.color
        if self._icon_widget is not None:
            self._icon_widget.icon_color = c

    def _draw_after_extra(self):
        if not self.show_separator:
            return
        palette = self._palette() or {}
        color = palette.get('outline_variant', (0.5, 0.5, 0.5, 1))
        inset_l, inset_r = self.separator_inset
        Color(*color)
        y = self.y
        Line(
            points=[
                self.x + inset_l, y,
                self.x + self.width - inset_r, y,
            ],
            width=1,
        )
    # ------------------------------------------------------------------ #
    #  AutoSizeMixin contract
    # ------------------------------------------------------------------ #

    def _measure_content(self):
        content_h = self._text_col.height if self._text_col else 20
        icon_h = self.icon_size if self.icon else 0
        content_h = max(content_h, icon_h)
        l, t, r, b = self.padding
        return (0, content_h + t + b)

    def _subscribe_content(self):
        self.bind(
            text=self._update_size,
            secondary_text=self._update_size,
            icon=self._update_size,
            padding=self._update_size,
            icon_size=self._update_size,
            text_spacing=self._update_size,
        )
        if self._primary is not None:
            self._primary.bind(texture_size=self._update_size)
        if self._secondary is not None:
            self._secondary.bind(texture_size=self._update_size)

    def _unsubscribe_content(self):
        self.unbind(
            text=self._update_size,
            secondary_text=self._update_size,
            icon=self._update_size,
            padding=self._update_size,
            icon_size=self._update_size,
            text_spacing=self._update_size,
        )
        if self._primary is not None:
            self._primary.unbind(texture_size=self._update_size)
        if self._secondary is not None:
            self._secondary.unbind(texture_size=self._update_size)

    # ------------------------------------------------------------------ #
    #  Font size
    # ------------------------------------------------------------------ #

    def _on_font_size_changed(self, instance, value):
        if self._primary is not None and value > 0:
            self._primary.font_size = value
            self._primary.texture_update()

    def _on_secondary_font_size_changed(self, instance, value):
        if self._secondary is not None and value > 0:
            self._secondary.font_size = value
            if self.secondary_text:
                self._secondary.texture_update()


Factory.register('StyledListItem', cls=StyledListItem)
