"""FieldRow — label + editor for one FieldSpec; writes via target_provider."""
from typing import Callable, Optional

from kivy.metrics import dp
from kivy.properties import ObjectProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label

from common.ui_tree import UINode
from common.ui_tree.enums import UNSET


class FieldRow(BoxLayout):
    vm = ObjectProperty(None, allownone=True)

    def __init__(self, key, spec, editor, vm,
                 target_provider: Callable[[], UINode],
                 initial_node: Optional[UINode] = None,
                 **kwargs):
        super().__init__(**kwargs)
        self.orientation = "horizontal"
        self.spacing = dp(4)
        self.size_hint_y = None
        self.height = dp(36)
        self.vm = vm
        self.key = key
        self._target_provider = target_provider

        label_text = (spec.label if spec and spec.label else key)
        lbl = Label(text=label_text, size_hint_x=None, width=dp(100),
                    halign="left", valign="middle")
        lbl.bind(size=lambda *a: setattr(lbl, "text_size", (lbl.width, None)))
        self.add_widget(lbl)
        self.add_widget(editor)

        value = None
        if initial_node is not None and key in initial_node.data:
            value = initial_node.data[key]
        elif spec is not None and spec.default is not UNSET:
            value = spec.default
        editor.load(value)

        self._editor = editor
        self._bind_editor(editor)

    def _bind_editor(self, editor):
        if hasattr(editor, "bind"):
            if hasattr(editor, "on_text_validate"):
                editor.bind(on_text_validate=lambda *a: self._apply())
            if hasattr(editor, "on_focus"):
                editor.bind(focus=lambda inst, val: self._apply() if not val else None)
            if hasattr(editor, "on_active"):
                editor.bind(active=lambda *a: self._apply())
            if hasattr(editor, "on_text") and hasattr(editor, "values"):
                editor.bind(text=lambda *a: self._apply())

    def _apply(self):
        if self.vm is None:
            return
        target = self._target_provider()
        if target is None:
            return
        value = self._editor.read() if hasattr(self._editor, "read") \
            else getattr(self._editor, "text", None)
        self.vm.set_node_prop(target, self.key, value)