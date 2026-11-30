"""
UI Editor — Kivy application entry point.
"""
from pathlib import Path

from kivy.app import App
from kivy.lang import Builder

from tools.ui_editor.vm.editor_vm import EditorVM

from .widgets.ui_editor_root import *

KV_DIR = Path(__file__).parent / "kv"





class UIEditorApp(App):
    title = "UI Editor"

    def build(self):
        for kv_file in KV_DIR.glob("*.kv"):
            Builder.load_file(str(kv_file))
        self.vm = EditorVM()
        root = UIEditorRoot()
        root.vm = self.vm
        return root


def run():
    UIEditorApp().run()