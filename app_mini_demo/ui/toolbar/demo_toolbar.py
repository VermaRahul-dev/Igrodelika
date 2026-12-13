# demos/toolbar_demo.py
"""
Демонстрация StyledToolBar.
Показывает:
  - кнопки только с текстом
  - кнопки только с иконкой
  - кнопки с иконкой + текст
  - fallback-колбэк on_tool_action
  - переопределение колбэка конкретной кнопки
  - перестроение тулбара через clear_tools()
"""
from kivy.app import App
from kivy.metrics import dp
from kivy.uix.scrollview import ScrollView

from ui_kit import (
    UI, Theme, StyledLabel, StyledBoxLayout,
    StyledToolBar,
)

ICONS = 'resources/icons/day/'


class ToolbarDemoApp(App):
    def build(self):
        UI.apply_theme(Theme(seed='#6750A4', mode='light'))

        root = StyledBoxLayout(
            orientation='vertical', style='',
            padding=dp(12), spacing=dp(16), size_hint=(1, 1),
        )

        root.add_widget(StyledLabel(
            text='1. Toolbar: text + icon + icon-only',
            style='title', size_hint_y=None, height=dp(28),
        ))
        tb1 = StyledToolBar(on_tool_action=self._on_global_action)
        tb1.add_tool(text='File')
        tb1.add_tool(text='Edit')
        tb1.add_tool(text='View')
        tb1.add_tool(icon=ICONS + 'menu.png')
        tb1.add_tool(icon=ICONS + 'settings.png')
        tb1.add_tool(icon=ICONS + 'search.png')
        root.add_widget(tb1)

        root.add_widget(StyledLabel(
            text='2. Toolbar: icon + text',
            style='title', size_hint_y=None, height=dp(28),
        ))
        tb2 = StyledToolBar(on_tool_action=self._on_global_action)
        tb2.add_tool(text='Save', icon=ICONS + 'save.png')
        tb2.add_tool(text='Share', icon=ICONS + 'share.png')
        tb2.add_tool(text='Delete', icon=ICONS + 'trash.png')
        root.add_widget(tb2)

        root.add_widget(StyledLabel(
            text='3. Toolbar: per-button callback wins over global',
            style='title', size_hint_y=None, height=dp(28),
        ))
        tb3 = StyledToolBar(on_tool_action=self._on_global_action)
        tb3.add_tool(
            text='Custom', icon=ICONS + 'star.png',
            on_release=lambda tid: self._log(f'CUSTOM callback: {tid}'),
        )
        tb3.add_tool(text='Global')  # попадёт в on_tool_action
        root.add_widget(tb3)

        root.add_widget(StyledLabel(
            text='4. Toolbar: rebuild',
            style='title', size_hint_y=None, height=dp(28),
        ))
        self.tb4 = StyledToolBar(on_tool_action=self._on_global_action)
        self.tb4.add_tool(text='One')
        self.tb4.add_tool(text='Two')
        root.add_widget(self.tb4)
        self.rebuild_btn = StyledLabel(
            text='(click toolbar buttons to see log below)',
            style='body-medium', size_hint_y=None, height=dp(24),
        )
        root.add_widget(self.rebuild_btn)

        # Лог
        root.add_widget(StyledLabel(
            text='Log:', style='title',
            size_hint_y=None, height=dp(24),
        ))
        self.log_label = StyledLabel(
            text='', style='body-medium',
            size_hint=(1, None), halign='left', valign='top',
            color=(0.2, 0.2, 0.2, 1),
        )
        self.log_label.bind(
            width=lambda inst, w: setattr(inst, 'text_size', (w, None)),
            texture_size=lambda inst, ts: setattr(inst, 'height', ts[1]),
        )
        scroll = ScrollView(size_hint=(1, 1))
        scroll.add_widget(self.log_label)
        root.add_widget(scroll)

        self._lines = []
        return root

    def _log(self, msg):
        print('[ToolbarDemo]', msg)
        self._lines.append(msg)
        if len(self._lines) > 20:
            self._lines = self._lines[-20:]
        self.log_label.text = '\n'.join(self._lines)

    def _on_global_action(self, tool_id):
        self._log(f'GLOBAL action: {tool_id}')
        if tool_id == 'Two':
            # Демонстрация перестройки
            self.tb4.clear_tools()
            self.tb4.add_tool(text='Rebuilt A')
            self.tb4.add_tool(text='Rebuilt B')
            self._log('toolbar 4 rebuilt')


if __name__ == '__main__':
    ToolbarDemoApp().run()