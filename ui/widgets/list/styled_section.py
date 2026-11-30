"""
StyledSection — non-selectable header for grouping items.
Uses StyledIcon for icons. Compact height, centered text/icon.
Click anywhere on the section works (text, icon, padding).
"""
from __future__ import annotations

from kivy.clock import Clock
from kivy.factory import Factory
from kivy.metrics import dp, sp
from kivy.properties import BooleanProperty, ColorProperty, NumericProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label

from ...mixins.styled_widget_mixin import StyledWidgetMixin
from ..styled_icon import StyledIcon


class StyledSection(ButtonBehavior, StyledWidgetMixin, BoxLayout):
    """Header row for a section (bold, primary colour, clickable to collapse)."""

    text = StringProperty('')
    icon = StringProperty('')
    icon_size = NumericProperty(20)
    font_size = NumericProperty(0)
    bold = BooleanProperty(True)
    collapsed = BooleanProperty(False)
    allow_folding = BooleanProperty(False)
    color = ColorProperty([0, 0, 0, 1])

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        kwargs.setdefault('style', 'list-section')
        kwargs.setdefault('size_hint_y', None)
        kwargs.setdefault('auto_size_y', True)
        kwargs.setdefault('height', dp(36))
        kwargs.setdefault('icon_size', dp(18))
        kwargs.setdefault('spacing', dp(8))

        self._label = None
        self._icon_widget = None
        self._chevron_widget = None

        super().__init__(**kwargs)

        if not self.font_size:
            self.font_size = sp(14)

        self.register_event_type('on_collapse')

        self._build_children()
        self._init_style(theme, explicit)
        self._apply_content_color()

        self.bind(
            text=self._on_text,
            icon=self._sync_icon,
            icon_size=self._sync_icon_size,
            font_size=self._on_font_size,
            bold=self._on_bold,
            allow_folding=self._sync_chevron,
            collapsed=self._sync_chevron,
            size=self._on_size_changed,
            padding=self._on_size_changed,
            spacing=self._on_size_changed,
        )

        Clock.schedule_once(self._sync_all, 0)

    def _sync_all(self, *_args):
        self._on_text(None, self.text)
        self._sync_icon()
        self._sync_chevron()
        self._apply_content_color()
        self._on_size_changed()

    def _build_children(self):
        self.orientation = 'horizontal'

        self._icon_widget = StyledIcon(
            icon_size=self.icon_size,
            size_hint=(None, None),
            size=(0, 0),
            pos_hint={'center_y': 0.5},
        )

        self._label = Label(
            text=self.text,
            font_size=self.font_size,
            bold=self.bold,
            halign='left',
            valign='middle',
            size_hint=(1, 1),
            pos_hint={'center_y': 0.5},
            shorten=True,
            shorten_from='right',
        )

        self._chevron_widget = StyledIcon(
            icon_size=self.icon_size,
            size_hint=(None, None),
            size=(0, 0),
            pos_hint={'center_y': 0.5},
        )

        self.add_widget(self._icon_widget)
        self.add_widget(self._label)
        self.add_widget(self._chevron_widget)

    def on_color(self, instance, value):
        self._apply_content_color()

    def _on_text(self, instance=None, value=None):
        if value is None:
            value = self.text
        if self._label is not None:
            self._label.text = value

    def _on_font_size(self, instance, value):
        if self._label is not None and value > 0:
            self._label.font_size = value
            self._label.texture_update()

    def _on_bold(self, instance, value):
        if self._label is not None:
            self._label.bold = bool(value)

    def _sync_icon_size(self, *a):
        self._sync_icon()
        self._sync_chevron()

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
            self._icon_widget.icon_color = self._state_content_color()
        else:
            self.spacing = 0
            self._icon_widget.asset = ''
            self._icon_widget.opacity = 0
            self._icon_widget.size = (0, 0)
        self._on_size_changed()

    def _sync_chevron(self, *a):
        if self._chevron_widget is None:
            return
        if self.allow_folding:
            s = self.icon_size
            self._chevron_widget.size = (s, s)
            self._chevron_widget.icon_size = s
            self._chevron_widget.asset = 'mdi:chevron-right' if self.collapsed else 'mdi:chevron-down'
            self._chevron_widget.icon_color = self._state_content_color()
        else:
            self._chevron_widget.asset = ''
            self._chevron_widget.opacity = 0
            self._chevron_widget.size = (0, 0)
        self._on_size_changed()

    def _on_size_changed(self, *a):
        if self._label is not None:
            icon_w = (self.icon_size + self.spacing) if self.icon else 0
            chev_w = (self.icon_size + self.spacing) if self.allow_folding else 0
            w = max(0, self.width - icon_w - chev_w - self.padding[0] - self.padding[2])
            h = max(0, self.height - self.padding[1] - self.padding[3])
            self._label.text_size = (w, h)

    def _apply_content_color(self):
        c = self._state_content_color()
        if self._label is not None:
            self._label.color = c
            self._label.disabled_color = c
        if self._icon_widget is not None:
            self._icon_widget.icon_color = c
        if self._chevron_widget is not None:
            self._chevron_widget.icon_color = c

    def _measure_content(self):
        icon_h = self.icon_size if (self.icon or self.allow_folding) else 0
        th = self._label.texture_size[1] if self._label else 0
        content_h = max(icon_h, th)
        l, t, r, b = self.padding
        return (0, max(dp(36), content_h + t + b))

    def _subscribe_content(self):
        self.bind(
            padding=self._update_size,
            icon_size=self._update_size,
        )
        if self._label is not None:
            self._label.bind(texture_size=self._update_size)

    def _unsubscribe_content(self):
        self.unbind(
            padding=self._update_size,
            icon_size=self._update_size,
        )
        if self._label is not None:
            self._label.unbind(texture_size=self._update_size)

    def on_collapse(self, *args):
        pass

    def on_release(self):
        if self.allow_folding:
            self.collapsed = not self.collapsed
            self.dispatch('on_collapse', self.collapsed)


Factory.register('StyledSection', cls=StyledSection)
