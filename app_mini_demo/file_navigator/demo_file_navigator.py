# demos/file_navigator_demo.py
"""
Demo: FileNavigator (styled VFS navigator).

Starts from the current working directory. Uses LocalFileEngine,
FileNavigator (styled with StyledRecycleView), and SelectionState
for current / selected tracking.

Keyboard:
    Up/Down       — move current
    Home/End      — first/last
    Space         — toggle selection
    Enter         — open current (navigate into folder or up via "..")
    Ctrl+A        — select all
    Ctrl+C        — copy selected to buffer
    Ctrl+X        — cut selected to buffer
    Ctrl+V        — paste buffer into current (if current is a directory)
"""
from kivy.app import App
from kivy.metrics import dp

from ui_kit import UI, Theme, StyledBoxLayout, StyledLabel
from ui_kit.widgets.file_navigator import FileNavigator
from vfs import LocalFileEngine


class FileNavigatorDemoApp(App):
    def build(self):
        UI.apply_theme(Theme(seed="#69B8E0", mode='light'))

        root = StyledBoxLayout(
            orientation='vertical',
            style='',
            padding=dp(8),
            spacing=dp(8),
            size_hint=(1, 1),
        )

        # Заголовок с текущим путём и активным элементом
        self.path_label = StyledLabel(
            text='Path: ...',
            style='title-medium',
            size_hint_y=None,
            height=dp(32),
            halign='left',
            valign='middle',
        )
        self.path_label.bind(
            width=lambda inst, w: setattr(inst, 'text_size', (w, None)),
        )
        root.add_widget(self.path_label)

        # Навигатор
        self.navigator = FileNavigator()
        self.navigator.rv.focus = True
        root.add_widget(self.navigator)
        

        # Подписки: обновляем заголовок при навигации и смене current
        self.navigator.vm.bind(opened_node=self._on_opened_node)
        self.navigator.vm.bind(ui_items=self._on_items_changed)
        self.navigator.state.bind(current=self._on_current_changed)

        # Первичное обновление
        self._update_path_label()

        return root

    # ------------------------------------------------------------------ #
    #  Колбэки
    # ------------------------------------------------------------------ #

    def _on_opened_node(self, instance, value):
        self._update_path_label()

    def _on_items_changed(self, instance, value):
        self._update_path_label()

    def _on_current_changed(self, instance, value):
        self._update_path_label()

    def _update_path_label(self):
        engine = self.navigator.vm.engine
        current_dir = getattr(engine.current_node, 'name', '?')
        idx = self.navigator.state.current
        items = self.navigator.adapter.items

        active = '—'
        if 0 <= idx < len(items):
            active = items[idx].get('text', '?')

        self.path_label.text = f'Path: {current_dir}   |   Current: {active}'


if __name__ == '__main__':
    FileNavigatorDemoApp().run()