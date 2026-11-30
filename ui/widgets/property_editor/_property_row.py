from __future__ import annotations

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.properties import BooleanProperty, NumericProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget

from ...mixins.styled_widget_mixin import StyledWidgetMixin
from ..styled_label import StyledLabel
from ._column_divider import _ColumnDivider


class _PropertyRow(StyledWidgetMixin, BoxLayout):
    """Single key-value row with synchronized split_ratio and theme-aware bottom border."""

    split_ratio = NumericProperty(0.42)
    show_separator = BooleanProperty(True)

    def __init__(self, owner_grid, name: str, editor: Widget, auto_translate: bool = True, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        kwargs.setdefault('style', 'property-row')
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        kwargs.setdefault('orientation', 'horizontal')
        kwargs.setdefault('size_hint', (1, None))
        kwargs.setdefault('height', dp(48))
        kwargs.setdefault('padding', [dp(12), dp(6), dp(12), dp(6)])
        kwargs.setdefault('spacing', 0)

        super().__init__(**kwargs)

        self._owner = owner_grid
        self._editor = editor

        self._name_lbl = StyledLabel(
            text=name,
            style='body-medium',
            auto_size=False,
            auto_translate=auto_translate,
            theme=theme,
            size_hint=(None, 1),
            halign='left',
            valign='middle',
            shorten=True,
            shorten_from='right',
        )
        self._divider = _ColumnDivider(
            owner_grid=owner_grid,
            size_hint=(None, 1),
            width=dp(16),
            drag_delta=owner_grid._on_divider_dragged,
        )
        self._editor_box = BoxLayout(
            orientation='horizontal',
            size_hint=(1, 1),
            padding=[dp(6), 0, 0, 0],
        )
        self._editor_box.add_widget(editor)

        self.add_widget(self._name_lbl)
        self.add_widget(self._divider)
        self.add_widget(self._editor_box)

        self._init_style(theme, explicit)
        self.bind(
            pos=self._layout_cols,
            size=self._layout_cols,
            split_ratio=self._layout_cols,
            show_separator=self._sync_separator,
        )
        Clock.schedule_once(self._layout_cols, 0)

    def _sync_separator(self, *_args):
        self.border_width = [0, 0, 0, 1] if self.show_separator else [0, 0, 0, 0]


    def _layout_cols(self, *_args):
        l, t, r, b = self.padding
        avail = max(dp(40), self.width - l - r - self._divider.width)
        left_w = max(dp(48), min(avail - dp(48), avail * float(self.split_ratio)))
        self._name_lbl.width = left_w
        self._name_lbl.text_size = (max(dp(10), left_w - dp(4)), self.height - t - b)
