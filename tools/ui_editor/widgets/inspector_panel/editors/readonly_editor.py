"""ReadonlyEditor — Label."""
from kivy.uix.label import Label


class ReadonlyEditor(Label):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.size_hint_y = None
        self.height = "32dp"
        self.halign = "left"
        self.valign = "middle"
        self.bind(size=lambda *a: setattr(self, "text_size", (self.width, None)))

    def load(self, value):
        self.text = "" if value is None else str(value)