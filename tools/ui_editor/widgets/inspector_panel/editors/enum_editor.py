"""EnumEditor — Spinner over [e.value for e in choices]."""
from kivy.uix.spinner import Spinner


class EnumEditor(Spinner):
    def __init__(self, choices=None, **kwargs):
        super().__init__(**kwargs)
        self.size_hint_y = None
        self.height = "32dp"
        self._choices = choices
        if choices is not None:
            self.values = [e.value for e in choices]
        self.bind(text=self._on_text)

    def _on_text(self, *a):
        pass  # bind in FieldRow

    def load(self, value):
        if value is None:
            self.text = ""
        else:
            self.text = getattr(value, "value", str(value))

    def read(self):
        txt = self.text
        if self._choices is not None:
            try:
                return self._choices(txt)
            except ValueError:
                return txt
        return txt