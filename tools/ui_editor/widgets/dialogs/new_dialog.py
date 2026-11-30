"""
NewDialog — pick what to create for a new UI file.

Options:
    App     -> new AppNode with empty screens
    Screen  -> single new ScreenNode
    Cancel  -> no-op

Result event:
    on_result(dialog, kind) where kind in ("app", "screen", None)
"""
from kivy.properties import StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView


class NewDialog(ModalView):
    """Modal dialog: create App or Screen."""

    title = StringProperty("New")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.size_hint = (0.5, 0.5)
        self.auto_dismiss = False
        self.register_event_type("on_result")
        self._build()

    def _build(self):
        root = BoxLayout(orientation="vertical", padding=16, spacing=12)

        root.add_widget(Label(
            text=self.title,
            size_hint_y=None,
            height="40dp",
            bold=True,
        ))

        root.add_widget(Label(
            text="What do you want to create?",
            size_hint_y=None,
            height="30dp",
        ))

        btn_app = Button(text="App (application)", size_hint_y=None, height="50dp")
        btn_app.bind(on_release=lambda *_: self._choose("app"))
        root.add_widget(btn_app)

        btn_screen = Button(text="Screen (single screen)", size_hint_y=None, height="50dp")
        btn_screen.bind(on_release=lambda *_: self._choose("screen"))
        root.add_widget(btn_screen)

        btn_cancel = Button(text="Cancel", size_hint_y=None, height="40dp")
        btn_cancel.bind(on_release=lambda *_: self._choose(None))
        root.add_widget(btn_cancel)

        self.add_widget(root)

    def _choose(self, kind):
        self.dispatch("on_result", kind)
        self.dismiss()

    def on_result(self, kind):
        """Override or bind. Default: no-op."""
        pass