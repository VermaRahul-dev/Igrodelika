"""PalettePanel — list of node types to add."""
from kivy.properties import ListProperty, ObjectProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label


class PalettePanel(BoxLayout):
    """Vertical palette of available node types."""

    vm = ObjectProperty(None, allownone=True)
    node_types = ListProperty([
        "button",
        "label",
        "container",
    ])

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "vertical"
        self.spacing = 4
        self.padding = 4
        self.size_hint_x = None
        self.width = "120dp"
        self._build()

    def _build(self):
        self.clear_widgets()
        self.add_widget(Label(
            text="Palette",
            size_hint_y=None,
            height="30dp",
            bold=True,
        ))
        for type_name in self.node_types:
            btn = Button(
                text=type_name,
                size_hint_y=None,
                height="40dp",
            )
            btn.bind(on_release=lambda inst, t=type_name: self._on_palette_click(t))
            self.add_widget(btn)

    def _on_palette_click(self, type_name: str):
        print(f"[PalettePanel] click {type_name!r}, self.vm = {self.vm}")
        if not self.vm:
            print("[PalettePanel] vm is None — skipping")
            return
        add_node = getattr(self.vm, "add_node", None)
        print(f"[PalettePanel] add_node = {add_node}")
        if add_node is not None:
            result = add_node(type_name)
            print(f"[PalettePanel] result = {result}")
        else:
            print("[PalettePanel] vm has no add_node method")