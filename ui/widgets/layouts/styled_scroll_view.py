from __future__ import annotations

from kivy.factory import Factory
from kivy.graphics import Color, InstructionGroup, Line, Rectangle, RoundedRectangle
from kivy.uix.scrollview import ScrollView

from ...mixins.styled_widget_mixin import StyledWidgetMixin, _any_nonzero
from ...mixins.auto_size_mixin import AutoSizeMixin

class StyledScrollView(StyledWidgetMixin, AutoSizeMixin, ScrollView):
    """ScrollView with theme inheritance, style background/border, and intact StencilView."""

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        kwargs.setdefault('style', '')
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        self._style_bg_group = InstructionGroup()
        self._style_fg_group = InstructionGroup()
        self._tracked_child = None

        super().__init__(**kwargs)

        # Вставляем фон в самый низ canvas.before (ДО StencilPush!),
        # а рамку — в самый конец canvas.after (ПОСЛЕ StencilPop!)
        self.canvas.before.insert(0, self._style_bg_group)
        self.canvas.after.add(self._style_fg_group)

        self.bind(pos=self._request_redraw, size=self._request_redraw)
        self._init_style(theme, explicit)

    def add_widget(self, widget, *args, **kwargs):
        super().add_widget(widget, *args, **kwargs)
        self._bind_scroll_child(widget)

    def remove_widget(self, widget, *args, **kwargs):
        if widget is self._tracked_child:
            widget.unbind(height=self._pin_short_content_top)
            self._tracked_child = None
        super().remove_widget(widget, *args, **kwargs)

    def _bind_scroll_child(self, child) -> None:
        if self._tracked_child is not None:
            self._tracked_child.unbind(height=self._pin_short_content_top)
        self._tracked_child = child
        child.bind(height=self._pin_short_content_top)
        self._pin_short_content_top()

    def _pin_short_content_top(self, *a) -> None:
        """Keep content pinned to the top when shorter than the viewport (e.g. folded sections)."""
        child = self._tracked_child
        if child is None or not self.do_scroll_y:
            return
        if child.height <= self.height:
            self.scroll_y = 1.0
            child.top = self.top

    def on_size(self, *a):
        if hasattr(super(), 'on_size'):
            super().on_size(*a)
        self._pin_short_content_top()

    def on_pos(self, *a):
        if hasattr(super(), 'on_pos'):
            super().on_pos(*a)
        self._pin_short_content_top()

    def _redraw(self, *a):
        if not hasattr(self, '_style_bg_group'):
            return

        self._style_bg_group.clear()
        self._style_fg_group.clear()

        # 1. Фон из стиля
        bg = self.background_color
        if bg and len(bg) >= 4 and bg[3] > 0:
            self._style_bg_group.add(Color(*bg))
            if _any_nonzero(self.border_radius):
                self._style_bg_group.add(RoundedRectangle(
                    pos=self.pos,
                    size=self.size,
                    radius=[float(v) for v in self.border_radius],
                ))
            else:
                self._style_bg_group.add(Rectangle(pos=self.pos, size=self.size))

        # 2. Рамка из стиля (сдвинутая внутрь на half)
        bw = self.border_width
        if _any_nonzero(bw):
            max_bw = max(bw)
            half = max_bw / 2.0
            col = (
                self.focused_border_color
                if (getattr(self, 'focus', False) and self.focused_border_color)
                else self.border_color
            )
            if col and len(col) >= 4 and col[3] > 0:
                self._style_fg_group.add(Color(*col))
                if _any_nonzero(self.border_radius):
                    r = max(0.0, float(self.border_radius[0]) - half)
                    self._style_fg_group.add(Line(
                        rounded_rectangle=[
                            self.x + half, self.y + half,
                            max(0.0, self.width - max_bw), max(0.0, self.height - max_bw),
                            r, r, r, r,
                        ],
                        width=max_bw,
                    ))
                else:
                    self._style_fg_group.add(Line(
                        rectangle=[
                            self.x + half, self.y + half,
                            max(0.0, self.width - max_bw), max(0.0, self.height - max_bw),
                        ],
                        width=max_bw,
                    ))


Factory.register('StyledScrollView', cls=StyledScrollView)
