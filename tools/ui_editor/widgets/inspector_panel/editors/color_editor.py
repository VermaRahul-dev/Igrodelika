"""ColorEditor — hex TextInput + color preview."""
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget


class ColorEditor(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "horizontal"
        self.spacing = dp(4)
        self.size_hint_y = None
        self.height = dp(36)

        self._input = TextInput(text="", multiline=False,
                                size_hint=(1, 1), height=dp(30))
        self.add_widget(self._input)

        self._preview = Widget(size_hint_x=None, width=dp(32))
        with self._preview.canvas:
            self._color = Color(1, 1, 1, 1)
            self._rect = Rectangle(pos=self._preview.pos, size=self._preview.size)
        self._preview.bind(pos=self._sync, size=self._sync)
        self.add_widget(self._preview)

    def _sync(self, *a):
        self._rect.pos = self._preview.pos
        self._rect.size = self._preview.size

    def load(self, value):
        self._input.text = "" if value is None else str(value)
        self._update_preview()

    def _update_preview(self):
        self._color.rgba = (1, 1, 1, 1)  # TODO: parse hex

    def read(self):
        return self._input.text.strip() or None