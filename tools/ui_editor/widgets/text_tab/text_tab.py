"""TextTab — raw text editor with sync to/from Visual."""
from kivy.properties import ObjectProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput


class TextTab(BoxLayout):
    vm = ObjectProperty(None, allownone=True)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.orientation = "vertical"
        self.spacing = 4
        self.padding = 4

        # Toolbar
        toolbar = BoxLayout(size_hint_y=None, height="40dp", spacing=4)
        btn_load = Button(text="Refresh from Visual")
        btn_load.bind(on_release=lambda *a: self._load_from_vm())
        btn_apply = Button(text="Apply to Visual")
        btn_apply.bind(on_release=lambda *a: self._apply_to_vm())
        toolbar.add_widget(btn_load)
        toolbar.add_widget(btn_apply)
        self.add_widget(toolbar)

        # Editor
        self._input = TextInput(multiline=True, font_name="RobotoMono-Regular")
        self.add_widget(self._input)

    def on_vm(self, instance, vm):
        if vm is not None:
            vm.bind(file_path=self._on_path_changed)
            self._load_from_vm()

    def _on_path_changed(self, *args):
        self._load_from_vm()

    def _load_from_vm(self):
        if self.vm:
            self._input.text = self.vm.sync_to_text()

    def _apply_to_vm(self):
        if self.vm:
            try:
                self.vm.sync_from_text(self._input.text)
            except Exception as e:
                self.vm.error = f"Syntax error: {e}"