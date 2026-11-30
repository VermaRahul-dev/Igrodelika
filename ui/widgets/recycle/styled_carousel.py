"""
StyledCarousel — horizontal card carousel built on StyledHorizontalRecycleView
with configurable card width (fixed dp/px/cm or viewport ratio), inertial
multi-item snapping, infinite loop mode, and optional bottom indicator dots.
"""
from __future__ import annotations

from kivy.factory import Factory
from kivy.metrics import dp
from kivy.properties import (
    BooleanProperty,
    NumericProperty,
    ObjectProperty,
    OptionProperty,
)
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget

from ...assets.metrics import resolve_metric
from ...mixins.styled_widget_mixin import StyledWidgetMixin
from ..recycle.styled_horizontal_recycle_view import StyledHorizontalRecycleView
from .styled_page_view import _PageDotsIndicator, _StaticWidgetsAdapter


class StyledCarousel(StyledWidgetMixin, BoxLayout):
    """Horizontal card carousel with inertial snapping, infinite loop, and indicator dots."""

    adapter = ObjectProperty(None, allownone=True)
    current_index = NumericProperty(0)

    item_width = ObjectProperty(0)
    item_width_ratio = NumericProperty(0.0)

    spacing = NumericProperty(0)
    padding_left = NumericProperty(0)
    padding_right = NumericProperty(0)
    padding_y = NumericProperty(0)

    snap_to = OptionProperty('center', options=('center', 'start', 'none'))
    loop = BooleanProperty(True)
    show_indicator = BooleanProperty(False)
    indicator_height = NumericProperty(0)

    def __init__(self, adapter=None, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        kwargs.setdefault('style', '')
        kwargs.setdefault('orientation', 'vertical')
        kwargs.setdefault('padding', 0)
        kwargs.setdefault('spacing', dp(12))
        kwargs.setdefault('padding_left', dp(16))
        kwargs.setdefault('padding_right', dp(16))
        kwargs.setdefault('padding_y', dp(8))
        kwargs.setdefault('indicator_height', dp(24))

        if 'item_width' not in kwargs and 'item_width_ratio' not in kwargs:
            kwargs['item_width_ratio'] = 0.75

        # StyledWidgetMixin.__init__ сам применит resolve_metric_deep ко всем kwargs
        super().__init__(**kwargs)

        self._static_adapter: _StaticWidgetsAdapter | None = None

        self._hrv = StyledHorizontalRecycleView(
            style='',
            item_width=self.item_width,
            item_width_ratio=float(self.item_width_ratio),
            spacing=float(self.spacing),
            padding_left=float(self.padding_left),
            padding_right=float(self.padding_right),
            padding_y=float(self.padding_y),
            snap_to=self.snap_to,
            loop=self.loop,
            paging_mode=False,
            overscan=dp(300),
            size_hint=(1, 1),
        )
        self.add_widget(self._hrv)

        self._indicator = _PageDotsIndicator(
            owner_page_view=self,
            size_hint=(1, None),
            height=float(self.indicator_height) if self.show_indicator else 0,
            opacity=1.0 if self.show_indicator else 0.0,
            on_dot_click=lambda idx: self.scroll_to_index(idx, animate=True),
        )
        self.add_widget(self._indicator)

        self._hrv.bind(current_index=self._on_hrv_index_changed)
        self.bind(
            adapter=self._on_adapter_changed,
            item_width=lambda inst, v: setattr(self._hrv, 'item_width', resolve_metric(v)),
            item_width_ratio=lambda inst, v: setattr(self._hrv, 'item_width_ratio', float(v)),
            spacing=lambda inst, v: setattr(self._hrv, 'spacing', float(resolve_metric(v))),
            padding_left=lambda inst, v: setattr(self._hrv, 'padding_left', float(resolve_metric(v))),
            padding_right=lambda inst, v: setattr(self._hrv, 'padding_right', float(resolve_metric(v))),
            padding_y=lambda inst, v: setattr(self._hrv, 'padding_y', float(resolve_metric(v))),
            snap_to=lambda inst, v: setattr(self._hrv, 'snap_to', v),
            loop=lambda inst, v: setattr(self._hrv, 'loop', bool(v)),
            show_indicator=self._on_indicator_visibility_changed,
            indicator_height=self._on_indicator_visibility_changed,
        )

        self._init_style(theme, explicit)
        if adapter is not None:
            self.adapter = adapter

    @property
    def item_count(self) -> int:
        if self.adapter is None:
            return 0
        return self.adapter.get_count()

    def add_item(self, widget: Widget) -> None:
        if self._static_adapter is None:
            self._static_adapter = _StaticWidgetsAdapter([])
            self.adapter = self._static_adapter
        self._static_adapter.items.append(widget)
        self.notify_data_changed()

    def clear_items(self) -> None:
        if self._static_adapter is not None:
            self._static_adapter.items.clear()
            self.notify_data_changed()

    def notify_data_changed(self) -> None:
        self._hrv.notify_data_changed()
        self._sync_indicator()

    def scroll_to_index(self, index: int, animate: bool = True, duration: float = 0.28) -> None:
        if self.item_count <= 0:
            return
        self._hrv.scroll_to_index(int(index), animate=animate, duration=duration)

    def next_item(self, animate: bool = True) -> None:
        if self.item_count > 0:
            self._hrv.scroll_by_steps(1, animate=animate)

    def prev_item(self, animate: bool = True) -> None:
        if self.item_count > 0:
            self._hrv.scroll_by_steps(-1, animate=animate)

    def _on_adapter_changed(self, instance, adapter):
        self._hrv.adapter = adapter
        self._sync_indicator()

    def _on_hrv_index_changed(self, instance, idx: int):
        self.current_index = idx
        self._indicator.current_page = idx

    def _on_indicator_visibility_changed(self, *a):
        if self.show_indicator:
            self._indicator.height = float(resolve_metric(self.indicator_height))
            self._indicator.opacity = 1.0
        else:
            self._indicator.height = 0
            self._indicator.opacity = 0.0
        self._sync_indicator()

    def _sync_indicator(self):
        self._indicator.page_count = self.item_count
        self._indicator.current_page = int(self.current_index)
        self._indicator._redraw()

    def _apply_content_color(self):
        self._indicator._redraw()


Factory.register('StyledCarousel', cls=StyledCarousel)
