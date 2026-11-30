"""DimensionEditor — '100dp' <-> (100, 'dp')."""
import re

from kivy.uix.textinput import TextInput

_DIM_RE = re.compile(r"^(-?\d+(?:\.\d+)?)\s*([a-z%]+)$")


def parse_dim(s):
    if not s:
        return None
    m = _DIM_RE.match(str(s).strip())
    if not m:
        return None
    num_s, unit = m.group(1), m.group(2)
    num = float(num_s) if "." in num_s else int(num_s)
    return (num, unit)


def format_dim(v):
    if isinstance(v, tuple) and len(v) == 2:
        return f"{v[0]}{v[1]}"
    return "" if v is None else str(v)


class DimensionEditor(TextInput):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.multiline = False
        self.size_hint_y = None
        self.height = "32dp"

    def load(self, value):
        self.text = format_dim(value)

    def read(self):
        return parse_dim(self.text)