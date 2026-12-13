# demos/two_panel_demo.py
"""
Two-panel file navigator demo (Norton Commander style).

- Two FileNavigators side by side.
- Click on a panel → it becomes active (focused), the other loses focus.
- Tab → switch focus between panels.
- Keyboard (Up/Down/Enter/Space) affects only the active panel.
- Active panel is highlighted with focus_border (primary).
"""
from pathlib import Path

from kivy.app import App
from kivy.core.window import Window
from kivy.metrics import dp

from ui_kit import UI, Theme, StyledBoxLayout
from ui_kit.widgets.file_navigator import FileNavigator
from vfs import LocalFileEngine


class TwoPanelDemoApp(App):
    def build(self):
        UI.apply_theme(Theme(seed='#6750A4', mode='light'))

        root = StyledBoxLayout(
            orientation='horizontal',
            style='',
            padding=dp(8),
            spacing=dp(8),
            size_hint=(1, 1),
        )

        cwd = Path.cwd().resolve()

        self.left_nav = FileNavigator(
            engine=LocalFileEngine(initial_path=cwd),
            size_hint=(0.5, 1),
        )
        self.left_nav.rv.focus = True
        self.right_nav = FileNavigator(
            engine=LocalFileEngine(initial_path=cwd),
            size_hint=(0.5, 1),
        )

        root.add_widget(self.left_nav)
        root.add_widget(self.right_nav)

        # --- синхронизация фокуса ---
        self.left_nav.rv.bind(
            focus=lambda inst, val: setattr(self.right_nav.rv, 'focus', False) if val else None
        )
        self.right_nav.rv.bind(
            focus=lambda inst, val: setattr(self.left_nav.rv, 'focus', False) if val else None
        )

        # --- активная левая по умолчанию ---
        self.left_nav.rv.focus = True

        # --- Tab: переключение фокуса ---
        Window.bind(on_key_down=self._on_key_down)

        return root

    def _on_key_down(self, window, key, scancode, codepoint, modifiers):
        if key == 9:   # Tab
            self._toggle_focus()
            return True
        return False

    def _toggle_focus(self):
        if self.left_nav.rv.focus:
            self.left_nav.rv.focus = False
            self.right_nav.rv.focus = True
        else:
            self.left_nav.rv.focus = True
            self.right_nav.rv.focus = False


if __name__ == '__main__':
    TwoPanelDemoApp().run()