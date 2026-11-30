"""PreviewPanel — real render of UINode tree into Kivy widgets."""
from kivy.properties import ObjectProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

from common.ui_tree import UINode
from common.ui_tree.enums import LayoutType


def _build_widget(node: UINode):
    """Recursively build a Kivy widget for a UINode."""
    if node is None:
        return None

    t = node.uitype
    data = node.data

    # 1. Container / Screen / Widget / Root
    if t in ("container", "screen", "widget", "root", "app"):
        box = BoxLayout(orientation="vertical", spacing=4, padding=4)
        
        # Применяем layout_manager.type (vbox/hbox)
        lm = data.get("layout_manager")
        if lm and isinstance(lm, UINode):
            lt = lm.data.get("type")
            if lt == LayoutType.HBOX or lt == "hbox":
                box.orientation = "horizontal"
            elif lt == LayoutType.VBOX or lt == "vbox":
                box.orientation = "vertical"
            # padding / spacing
            if "padding" in lm.data:
                p = lm.data["padding"]
                if isinstance(p, tuple) and len(p) == 2:
                    box.padding = (p[0], p[0], p[0], p[0]) # dummy, Kivy padding is 4-tuple
            if "spacing" in lm.data:
                s = lm.data["spacing"]
                if isinstance(s, tuple) and len(s) == 2:
                    box.spacing = s[0]

        for child in node.get_ui_children():
            w = _build_widget(child)
            if w is not None:
                box.add_widget(w)
        return box

    # 2. Button
    if t == "button":
        text = data.get("text", "")
        btn = Button(text=str(text))
        # layout
        lay = data.get("layout")
        if lay and isinstance(lay, UINode):
            if "width" in lay.data:
                btn.size_hint_x = None
                w = lay.data["width"]
                btn.width = w[0] if isinstance(w, tuple) else 100
        return btn

    # 3. Label
    if t == "label":
        text = data.get("text", "")
        lbl = Label(text=str(text))
        return lbl

    # Unknown -> just a label
    return Label(text=f"[{t}]")


class PreviewPanel(BoxLayout):
    vm = ObjectProperty(None, allownone=True)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "vertical"
        self.spacing = 4
        self.padding = 4

        self.add_widget(Label(text="Preview", size_hint_y=None, height="30dp", bold=True))

        self._scroll = ScrollView()
        self._container = BoxLayout(orientation="vertical", size_hint_y=None)
        self._container.bind(minimum_height=self._container.setter("height"))
        self._scroll.add_widget(self._container)
        self.add_widget(self._scroll)

    def on_vm(self, instance, vm):
        if vm is not None:
            vm.bind(loaded_root=self._rebuild)
            vm.bind(on_tree_changed=self._rebuild)
            self._rebuild()

    def _rebuild(self, *args):
        self._container.clear_widgets()
        if not self.vm or not self.vm.loaded_root:
            self._container.add_widget(Label(text="(no UI)"))
            return

        root = self.vm.loaded_root
        # Если root - это обертка (root), рисуем всех его детей
        if root.uitype == "root":
            for child in root.get_ui_children():
                w = _build_widget(child)
                if w: self._container.add_widget(w)
        else:
            w = _build_widget(root)
            if w: self._container.add_widget(w)