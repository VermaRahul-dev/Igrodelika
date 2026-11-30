"""NumberEditor — TextInput with float filter."""
from kivy.uix.textinput import TextInput


class NumberEditor(TextInput):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.multiline = False
        self.input_filter = "float"
        self.size_hint_y = None
        self.height = "32dp"

    def load(self, value):
        self.text = "" if value is None else str(value)