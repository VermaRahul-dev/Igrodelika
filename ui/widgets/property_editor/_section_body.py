from __future__ import annotations
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.stencilview import StencilView

class _SectionBody(StencilView, BoxLayout):
    """Clipped accordion body for rows inside a collapsible property section."""

    def __init__(self, spacing=0, **kwargs):
        kwargs.setdefault('orientation', 'vertical')
        kwargs.setdefault('size_hint', (1, None))
        kwargs.setdefault('spacing', spacing)
        kwargs.setdefault('height', 0)
        super().__init__(**kwargs)
        self._locked = False
        self.bind(
            minimum_height=self._on_min_height,
            height=self._on_height_clip,
        )

    def _on_min_height(self, _inst, value):
        if not self._locked:
            self.height = value

    def _on_height_clip(self, _inst, value):
        # Гасим прозрачность у самого края сворачивания, чтобы TextInput не пробивал Stencil
        if value <= 2:
            self.opacity = 0.0
        elif not self._locked:
            self.opacity = 1.0

    def on_touch_down(self, touch):
        return False if self.height <= 1 else super().on_touch_down(touch)

    def on_touch_move(self, touch):
        return False if self.height <= 1 else super().on_touch_move(touch)

    def on_touch_up(self, touch):
        return False if self.height <= 1 else super().on_touch_up(touch)