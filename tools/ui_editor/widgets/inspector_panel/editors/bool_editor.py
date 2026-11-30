"""BoolEditor — CheckBox."""
from kivy.uix.checkbox import CheckBox


class BoolEditor(CheckBox):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.size_hint = (None, None)
        self.size = ("32dp", "32dp")

    def load(self, value):
        self.active = bool(value)

    def read(self):
        return self.active