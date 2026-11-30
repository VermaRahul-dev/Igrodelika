"""IdEditor — TextInput + Apply for node id (validates format, calls rename_node)."""
import re

from kivy.properties import ObjectProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput

_ID_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_RESERVED = {"uitype", "id", "name"}


class IdEditor(BoxLayout):
    vm = ObjectProperty(None, allownone=True)
    node = ObjectProperty(None, allownone=True)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "horizontal"
        self.spacing = 4
        self.size_hint_y = None
        self.height = "32dp"

        self._input = TextInput(text="", multiline=False, size_hint=(1, 1))
        self._input.bind(on_text_validate=lambda *_: self._apply())
        self.add_widget(self._input)

        self._btn = Button(text="Apply", size_hint_x=None, width="60dp")
        self._btn.bind(on_release=lambda *_: self._apply())
        self.add_widget(self._btn)

    def load(self, node):
        self.node = node
        self._input.text = (node.node_id or "") if node is not None else ""
        self._btn.disabled = node is None
        self._input.background_color = (1, 1, 1, 1)

    def _apply(self):
        if self.node is None or self.vm is None:
            return
        new_id = self._input.text.strip()
        if not _ID_RE.match(new_id) or new_id in _RESERVED:
            self._input.background_color = (1, 0.6, 0.6, 1)
            return
        self._input.background_color = (1, 1, 1, 1)
        ok = self.vm.rename_node(self.node, new_id)
        if not ok:
            self._input.background_color = (1, 0.6, 0.6, 1)