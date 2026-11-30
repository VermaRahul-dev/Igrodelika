"""
UI Editor — Kivy application entry point.
"""
from pathlib import Path

from kivy.properties import ObjectProperty
from kivy.uix.boxlayout import BoxLayout

from tools.ui_editor.widgets.dialogs.file_dialog import FileDialog
from tools.ui_editor.widgets.dialogs.new_dialog import NewDialog


class UIEditorRoot(BoxLayout):
    """Root widget — loaded from main.kv."""
    vm = ObjectProperty(None, allownone=True)

    # ------------------------------------------------------------------ #
    #  New
    # ------------------------------------------------------------------ #

    def on_new_pressed(self):
        dialog = NewDialog()
        dialog.bind(on_result=self._on_new_result)
        dialog.open()

    def _on_new_result(self, dialog, kind):
        if not self.vm or kind is None:
            return
        if kind == "app":
            self.vm.new_app()
        elif kind == "screen":
            self.vm.new_screen()

    # ------------------------------------------------------------------ #
    #  Open / Save
    # ------------------------------------------------------------------ #

    def on_open_pressed(self):
        dialog = FileDialog(
            mode="open",
            title="Open UI File",
            filters=["*.txt", "*.ui", "*.scr"],
            start_path=str(Path.cwd()),
        )
        dialog.bind(on_result=self._on_open_result)
        dialog.open()

    def _on_open_result(self, dialog, path):
        if path and self.vm:
            try:
                self.vm.open(path)
            except Exception as exc:
                self.vm.error = f"Failed to open: {exc}"

    def on_save_pressed(self):
        if not self.vm:
            return
        if self.vm.file_path:
            self.vm.save()
        else:
            self.on_save_as_pressed()

    def on_save_as_pressed(self):
        if not self.vm:
            return
        dialog = FileDialog(
            mode="save",
            title="Save As",
            filters=["*.txt"],
            start_path=str(Path.cwd()),
        )
        dialog.bind(on_result=self._on_save_as_result)
        dialog.open()

    def _on_save_as_result(self, dialog, path):
        if path and self.vm:
            try:
                self.vm.save_as(path)
            except Exception as exc:
                self.vm.error = f"Failed to save: {exc}"