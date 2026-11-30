"""
FileDialog — modal file picker for Open / Save operations.

Wraps kivy.uix.filechooser.FileChooserListView in a ModalView.
"""
from pathlib import Path
from typing import Optional

from kivy.properties import ObjectProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView


class FileDialog(ModalView):
    """
    Modal file dialog.

    Usage:
        dialog = FileDialog(
            mode="open",   # or "save"
            title="Open UI File",
            filters=["*.txt", "*.ui", "*.scr"],
            start_path=str(Path.cwd()),
        )
        dialog.bind(on_result=self._on_result)
        dialog.open()

    Callback:
        on_result(dialog, path_or_None) — path (str) or None if cancelled
    """

    mode = StringProperty("open")       # "open" / "save"
    title = StringProperty("Select File")
    filters = ObjectProperty([])        # list of patterns: ["*.txt", "*.ui"]
    start_path = StringProperty("")
    filename = StringProperty("")       # for save mode (filename input)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.size_hint = (0.9, 0.9)
        self.auto_dismiss = False
        self.register_event_type("on_result")
        self._build()

    def _build(self):
        root = BoxLayout(orientation="vertical", padding=8, spacing=8)

        # Title
        root.add_widget(Label(
            text=self.title,
            size_hint_y=None,
            height="30dp",
            bold=True,
        ))

        # File chooser
        self._chooser = FileChooserListView(
            path=self.start_path or str(Path.cwd()),
            filters=self.filters,
            size_hint=(1, 1),
        )
        root.add_widget(self._chooser)

        # Filename input (save mode)
        if self.mode == "save":
            from kivy.uix.textinput import TextInput
            row = BoxLayout(size_hint_y=None, height="35dp", spacing=8)
            row.add_widget(Label(text="File name:", size_hint_x=None, width="100dp"))
            self._filename_input = TextInput(
                text=self.filename,
                multiline=False,
                size_hint=(1, 1),
            )
            row.add_widget(self._filename_input)
            root.add_widget(row)
        else:
            self._filename_input = None

        # Buttons
        buttons = BoxLayout(size_hint_y=None, height="40dp", spacing=8)
        btn_cancel = Button(text="Cancel", on_release=lambda *_: self._cancel())
        btn_ok_text = "Save" if self.mode == "save" else "Open"
        btn_ok = Button(text=btn_ok_text, on_release=lambda *_: self._ok())
        buttons.add_widget(btn_cancel)
        buttons.add_widget(btn_ok)
        root.add_widget(buttons)

        self.add_widget(root)

    def _ok(self):
        result_path: Optional[str] = None

        if self.mode == "open":
            selection = self._chooser.selection
            if selection:
                result_path = selection[0]
        else:
            name = self._filename_input.text.strip() if self._filename_input else ""
            if name:
                current = self._chooser.path
                result_path = str(Path(current) / name)
            elif self._chooser.selection:
                result_path = self._chooser.selection[0]

        self.dispatch("on_result", result_path)
        self.dismiss()

    def _cancel(self):
        self.dispatch("on_result", None)
        self.dismiss()

    def on_result(self, path: Optional[str]):
        """Override or bind to this event. Default: no-op."""
        pass