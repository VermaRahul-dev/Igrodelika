"""TreePanel — header + scrollable TreeLayout."""
from kivy.properties import ObjectProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

from .tree_layout import TreeLayout


class TreePanel(BoxLayout):
    vm = ObjectProperty(None, allownone=True)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "vertical"
        self.spacing = 4
        self.padding = 4

        self.add_widget(Label(text="Tree", size_hint_y=None, height="30dp", bold=True))

        self._tree_layout = TreeLayout()
        scroll = ScrollView()
        scroll.add_widget(self._tree_layout)
        self.add_widget(scroll)

    def on_vm(self, instance, vm):
        self._tree_layout.vm = vm
        if vm is not None:
            vm.bind(loaded_root=self._on_tree_changed)
            vm.bind(on_tree_changed=self._on_tree_changed)
            vm.bind(selected_node=self._on_selected_changed)
            self._on_tree_changed()

    def _on_tree_changed(self, *args):
        if self.vm:
            self._tree_layout.set_root(self.vm.loaded_root)
            self._highlight_selected(self.vm.selected_node)

    def _on_selected_changed(self, *args):
        if self.vm:
            self._highlight_selected(self.vm.selected_node)

    def _highlight_selected(self, uinode):
        for widget in self._tree_layout._widget_by_wrapper.values():
            widget.set_selected(widget.wrapper.uinode is uinode)