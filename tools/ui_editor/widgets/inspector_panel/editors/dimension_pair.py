"""DimensionPairEditor — (100dp, 100%) <-> two TextInputs."""
from kivy.uix.boxlayout import BoxLayout

from .dimension_editor import DimensionEditor


class DimensionPairEditor(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "horizontal"
        self.spacing = 4
        self.size_hint_y = None
        self.height = "32dp"
        self._a = DimensionEditor()
        self._b = DimensionEditor()
        self.add_widget(self._a)
        self.add_widget(self._b)

    def load(self, value):
        if isinstance(value, (list, tuple)) and len(value) == 2:
            self._a.load(value[0])
            self._b.load(value[1])
        else:
            self._a.load(None)
            self._b.load(None)

    def read(self):
        a = self._a.read()
        b = self._b.read()
        if a is None or b is None:
            return None
        return (a, b)