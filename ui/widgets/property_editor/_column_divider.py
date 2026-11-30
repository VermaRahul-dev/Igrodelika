from kivy.core.window import Window
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.properties import  ObjectProperty
from kivy.uix.widget import Widget

class _ColumnDivider(Widget):
    """Draggable vertical splitter bar between property name and editor."""

    drag_delta = ObjectProperty(None, allownone=True)

    def __init__(self, owner_grid, **kwargs):
        super().__init__(**kwargs)
        self._owner = owner_grid
        self._grabbed = False
        self._hovered = False
        self._start_x = 0.0
        self._start_ratio = 0.42
        Window.bind(mouse_pos=self._on_mouse_pos)
        self.bind(pos=self._redraw, size=self._redraw)

    def _on_mouse_pos(self, _win, pos):
        if self.get_root_window() is None:
            return
        inside = self.collide_point(*self.to_widget(*pos))
        if inside != self._hovered:
            self._hovered = inside
            Window.set_system_cursor('size_we' if inside or self._grabbed else 'arrow')
            self._redraw()

    def _redraw(self, *_args):
        self.canvas.clear()
        if self.width <= 0 or self.height <= 0:
            return
        palette = self._owner._palette() if hasattr(self._owner, '_palette') else {}
        if self._grabbed or self._hovered:
            col = tuple(palette.get('primary', (0.4, 0.31, 0.64, 1.0)))
            w = dp(2)
        else:
            col = tuple(palette.get('outline_variant', (0.78, 0.78, 0.82, 1.0)))
            w = 1
        cx = self.x + self.width / 2.0
        with self.canvas:
            Color(*col)
            Rectangle(pos=(cx - w / 2.0, self.y), size=(w, self.height))

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            touch.grab(self)
            self._grabbed = True
            self._start_x = float(touch.x)
            self._start_ratio = float(self._owner.split_ratio)
            Window.set_system_cursor('size_we')
            self._redraw()
            return True
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if touch.grab_current is self and self._grabbed:
            if callable(self.drag_delta):
                dx = float(touch.x) - self._start_x
                self.drag_delta(self._start_ratio, dx)
            return True
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if touch.grab_current is self and self._grabbed:
            touch.ungrab(self)
            self._grabbed = False
            Window.set_system_cursor('size_we' if self._hovered else 'arrow')
            self._redraw()
            return True
        return super().on_touch_up(touch)