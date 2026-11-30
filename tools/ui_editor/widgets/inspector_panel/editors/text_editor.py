"""TextEditor — single/multiline TextInput for text/code fields."""
from kivy.metrics import dp
from kivy.properties import BooleanProperty
from kivy.uix.textinput import TextInput


class TextEditor(TextInput):
    multiline = BooleanProperty(False)

    def __init__(self, multiline=False, **kwargs):
        super().__init__(**kwargs)
        self.multiline = multiline
        self.size_hint_y = None
        self.height = dp(80) if multiline else dp(36)

    def load(self, value):
        self.text = "" if value is None else str(value)