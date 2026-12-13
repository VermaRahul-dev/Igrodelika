"""
StyledPageView — full-viewport horizontal page swiper built on
StyledHorizontalRecycleView with optional page indicator dots.
"""
from __future__ import annotations

from typing import Any

from kivy.factory import Factory
from kivy.graphics import Color, Ellipse, RoundedRectangle
from kivy.metrics import dp
from kivy.properties import (
    BooleanProperty,
    NumericProperty,
    ObjectProperty,
)
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.widget import Widget

from asset_kit.screen_metrics import resolve_metric
from ...mixins.styled_widget_mixin import StyledWidgetMixin
from ..recycle.styled_horizontal_recycle_view import StyledHorizontalRecycleView
from ..recycle.styled_recycle_adapter import StyledRecycleAdapter


class _StaticWidgetsAdapter(StyledRecycleAdapter):
    """Internal adapter wrapping a list of pre-built Widget instances."""

    def get_view_type(self, index: int, item: Any) -> str:
        return 'static-page'

    def create_view(self, view_type: str) -> Widget:
        return FloatLayout(size_hint=(None, None))

    def bind_view(self, view: Widget, index: int, item: Any) -> None:
        view.clear_widgets()
        if item.parent is not None:
            item.parent.remove_widget(item)
        item.size_hint = (1, 1)
        item.pos_hint = {'x': 0, 'y': 0}
        view.add_widget(item)

    def unbind_view(self, view: Widget) -> None:
        view.clear_widgets()


class _PageDotsIndicator(Widget):
    """Theme-aware page indicator dots with click-to-jump support."""

    page_count = NumericProperty(0)
    current_page = NumericProperty(0)
    on_dot_click = ObjectProperty(None, allownone=True)

    def __init__(self, owner_page_view, **kwargs):
        super().__init__(**kwargs)
        self._owner = owner_page_view
        self.bind(
            pos=self._redraw,
            size=self._redraw,
            page_count=self._redraw,
            current_page=self._redraw,
        )

    def _palette(self) -> dict:
        owner = self._owner
        if owner is not None and hasattr(owner, '_palette'):
            try:
                return owner._palette()
            except Exception:
                pass
        return {}

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos) or self.page_count <= 0:
            return super().on_touch_down(touch)

        dot_d = dp(8)
        active_w = dp(20)
        gap = dp(8)
        total_w = active_w + max(0, self.page_count - 1) * (dot_d + gap)
        start_x = self.x + (self.width - total_w) / 2.0

        cur_x = start_x
        for i in range(self.page_count):
            w = active_w if i == self.current_page else dot_d
            if (cur_x - gap / 2.0) <= touch.x <= (cur_x + w + gap / 2.0):
                if callable(self.on_dot_click):
                    self.on_dot_click(i)
                return True
            cur_x += w + gap

        return super().on_touch_down(touch)

    def _redraw(self, *a):
        self.canvas.clear()
        count = int(self.page_count)
        if count <= 1 or self.width <= 0 or self.height <= 0:
            return

        palette = self._palette()
        active_col = tuple(palette.get('primary', (0.4, 0.31, 0.64, 1.0)))
        inactive_col = tuple(palette.get('outline_variant', (0.75, 0.73, 0.78, 1.0)))

        dot_d = dp(8)
        active_w = dp(20)
        gap = dp(8)

        total_w = active_w + (count - 1) * (dot_d + gap)
        x = self.x + (self.width - total_w) / 2.0
        y = self.y + (self.height - dot_d) / 2.0

        with self.canvas:
            for i in range(count):
                if i == int(self.current_page):
                    Color(*active_col)
                    RoundedRectangle(
                        pos=(x, y),
                        size=(active_w, dot_d),
                        radius=[dot_d / 2.0],
                    )
                    x += active_w + gap
                else:
                    Color(*inactive_col)
                    Ellipse(pos=(x, y), size=(dot_d, dot_d))
                    x += dot_d + gap


class StyledPageView(StyledWidgetMixin, BoxLayout):
    """Full-screen page swiper with optional bottom indicator dots."""

    adapter = ObjectProperty(None, allownone=True)
    current_page = NumericProperty(0)
    show_indicator = BooleanProperty(False)
    indicator_height = NumericProperty(0)

    def __init__(self, adapter=None, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        kwargs.setdefault('style', '')
        kwargs.setdefault('orientation', 'vertical')
        kwargs.setdefault('padding', 0)
        kwargs.setdefault('spacing', 0)
        kwargs.setdefault('indicator_height', dp(28))

        # StyledWidgetMixin.__init__ сам применит resolve_metric_deep ко всем kwargs
        super().__init__(**kwargs)

        self._static_adapter: _StaticWidgetsAdapter | None = None

        self._hrv = StyledHorizontalRecycleView(
            style='',
            item_width_ratio=1.0,
            spacing=0,
            padding_left=0,
            padding_right=0,
            padding_y=0,
            snap_to='start',
            paging_mode=True,
            loop=False,
            overscan=dp(400),
            size_hint=(1, 1),
        )
        self.add_widget(self._hrv)

        self._indicator = _PageDotsIndicator(
            owner_page_view=self,
            size_hint=(1, None),
            height=float(self.indicator_height) if self.show_indicator else 0,
            opacity=1.0 if self.show_indicator else 0.0,
            on_dot_click=lambda idx: self.scroll_to_page(idx, animate=True),
        )
        self.add_widget(self._indicator)

        self._hrv.bind(current_index=self._on_hrv_index_changed)
        self.bind(
            adapter=self._on_adapter_changed,
            show_indicator=self._on_indicator_visibility_changed,
            indicator_height=self._on_indicator_visibility_changed,
        )

        self._init_style(theme, explicit)
        if adapter is not None:
            self.adapter = adapter

    @property
    def page_count(self) -> int:
        if self.adapter is None:
            return 0
        return self.adapter.get_count()

    def add_page(self, widget: Widget) -> None:
        if self._static_adapter is None:
            self._static_adapter = _StaticWidgetsAdapter([])
            self.adapter = self._static_adapter
        self._static_adapter.items.append(widget)
        self.notify_data_changed()

    def clear_pages(self) -> None:
        if self._static_adapter is not None:
            self._static_adapter.items.clear()
            self.notify_data_changed()

    def notify_data_changed(self) -> None:
        self._hrv.notify_data_changed()
        self._sync_indicator()

    def scroll_to_page(self, index: int, animate: bool = True, duration: float = 0.25) -> None:
        if self.page_count <= 0:
            return
        idx = max(0, min(self.page_count - 1, int(index)))
        self._hrv.scroll_to_index(idx, animate=animate, duration=duration)

    def next_page(self, animate: bool = True) -> None:
        if self.current_page + 1 < self.page_count:
            self.scroll_to_page(int(self.current_page) + 1, animate=animate)

    def prev_page(self, animate: bool = True) -> None:
        if self.current_page > 0:
            self.scroll_to_page(int(self.current_page) - 1, animate=animate)

    def _on_adapter_changed(self, instance, adapter):
        self._hrv.adapter = adapter
        self._sync_indicator()

    def _on_hrv_index_changed(self, instance, idx: int):
        self.current_page = idx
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
        self._indicator.page_count = self.page_count
        self._indicator.current_page = int(self.current_page)
        self._indicator._redraw()

    def _apply_content_color(self):
        self._indicator._redraw()


Factory.register('StyledPageView', cls=StyledPageView)
