"""VisualTab — palette + tree + preview + inspector."""
from kivy.properties import ObjectProperty
from kivy.uix.boxlayout import BoxLayout


class VisualTab(BoxLayout):
    vm = ObjectProperty(None, allownone=True)

    # (из kv по id)
    palette = ObjectProperty(None, allownone=True)
    tree = ObjectProperty(None, allownone=True)
    preview = ObjectProperty(None, allownone=True)
    inspector = ObjectProperty(None, allownone=True)

    def on_kv_post(self, base_widget):
        super().on_kv_post(base_widget)
        self._apply_vm()

    def on_vm(self, *args):
        self._apply_vm()

    def _apply_vm(self):
        for w in (self.palette, self.tree, self.preview, self.inspector):
            if w is not None and hasattr(w, "vm"):
                w.vm = self.vm