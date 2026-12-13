"""
Demo: StyledRecycleListAdapter with UI defined via KV string and StyledToolBar
using StyledCheckBox, StyledWidgetMixin, and StyledLabel.
"""
from __future__ import annotations

from kivy.app import App
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ObjectProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout

from ui_kit import (
    UI,
    Theme,
    StyledBoxLayout,
    StyledCheckBox,
    StyledLabel,
    StyledRecycleView,
)
from ui_kit.mixins.styled_widget_mixin import StyledWidgetMixin
from ui_kit.widgets.recycle.styled_recycle_list_adapter import (
    StyledRecycleListAdapter,
)
from ui_kit.widgets.styled_tool_bar import StyledToolBar


# ------------------------------------------------------------------ #
#  1. Custom Widgets
# ------------------------------------------------------------------ #
class PassiveStyledCheckBox(StyledCheckBox):
    def on_touch_down(self, touch):
        return False

    def on_touch_up(self, touch):
        return False


class KVTaskRow(ButtonBehavior, StyledWidgetMixin, BoxLayout):
    value = ObjectProperty(None, allownone=True)
    selected = BooleanProperty(False)
    selectable = BooleanProperty(True)
    auto_select_on_click = BooleanProperty(True)

    text = StringProperty('')
    secondary_text = StringProperty('')
    icon_source = StringProperty('')
    is_checked = BooleanProperty(False)

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        kwargs.setdefault('style', 'list-item')
        kwargs.setdefault('track_hover', True)
        kwargs.setdefault('allow_ripple', True)
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}
        super().__init__(**kwargs)
        self._init_style(theme, explicit)


class RootWidget(StyledBoxLayout):
    pass


# ------------------------------------------------------------------ #
#  2. Factory and Binder
# ------------------------------------------------------------------ #
def row_factory():
    return KVTaskRow(auto_translate=False)


def row_binder(view, index, item):
    view.text = item.get('text', '')
    view.secondary_text = item.get('secondary_text', '')
    view.icon_source = item.get('icon', '')
    view.is_checked = bool(item.get('checked', False))
    view.value = item.get('value', None)
    view.selected = bool(item.get('_selected', False))


# ------------------------------------------------------------------ #
#  3. KV String (UI Definition)
# ------------------------------------------------------------------ #
KV_STRING = """
#:import dp kivy.metrics.dp

<KVTaskRow>:
    orientation: 'horizontal'
    size_hint_y: None
    height: dp(56)
    padding: [dp(16), dp(8), dp(16), dp(8)]
    spacing: dp(12)

    PassiveStyledCheckBox:
        checked: root.is_checked
        size_hint: (None, None)
        size: (dp(24), dp(24))
        pos_hint: {'center_y': 0.5}

    StyledIcon:
        icon_source: root.icon_source
        icon_size: dp(24)
        size_hint: (None, None)
        width: dp(24) if root.icon_source else 0
        height: dp(24) if root.icon_source else 0
        opacity: 1 if root.icon_source else 0
        pos_hint: {'center_y': 0.5}
        role: 'on_surface_variant'

    BoxLayout:
        orientation: 'vertical'
        size_hint_x: 1
        spacing: dp(2)

        StyledLabel:
            text: root.text
            style: 'body-large'
            auto_translate: False
            halign: 'left'
            valign: 'bottom'
            size_hint_y: 0.55
            text_size: self.size

        StyledLabel:
            text: root.secondary_text
            style: 'body-small'
            auto_translate: False
            halign: 'left'
            valign: 'top'
            size_hint_y: 0.45
            text_size: self.size
            opacity: 1 if root.secondary_text else 0

<RootWidget>:
    orientation: 'vertical'
    style: 'panel'
    padding: dp(12)
    spacing: dp(8)

    StyledToolBar:
        id: toolbar
        size_hint_y: None
        height: dp(56)

    StyledRecycleView:
        id: rv
        adapter: app.adapter
        padding_x: dp(12)
        spacing: dp(4)

    StyledLabel:
        text: app.log_text
        style: 'body-medium'
        auto_translate: False
        size_hint_y: None
        height: dp(48)
        halign: 'left'
        valign: 'middle'
        padding: (dp(8), dp(4))
        text_size: self.width - dp(16), None
"""
# ------------------------------------------------------------------ #
#  4. App
# ------------------------------------------------------------------ #
class RecycleKVDemoApp(App):
    log_text = StringProperty('Ready')

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._theme_mode = 'light'
        self._mode_index = 0
        self._modes = ['none', 'single', 'single-toggle', 'multiple']

    def build(self):
        UI.apply_theme(Theme(seed='#6750A4', mode=self._theme_mode))
        Builder.load_string(KV_STRING)

        data = []
        for i in range(200):
            if i % 3 == 0:
                icon = 'folder'
            elif i % 3 == 1:
                icon = 'file-outline'
            else:
                icon = 'cog'

            data.append({
                'text': f'Task #{i}',
                'secondary_text': f'Description {i}',
                'icon': icon,
                'value': i,
                'item_id': f'task-{i}',
                'checked': i % 3 == 0,
            })

        self.adapter = StyledRecycleListAdapter(
            data,
            item_factory=row_factory,
            item_binder=row_binder,
            selection_mode=self._modes[self._mode_index],
            auto_translate=False,
            on_click_item=self._on_click,
            on_change_selection=self._on_selection,
            show_separator=True,
            separator_inset=dp(64),
        )

        return RootWidget()

    def on_start(self):
        """Наполняем тулбар после создания root."""
        if self.root and hasattr(self.root, 'ids'):
            toolbar = self.root.ids.get('toolbar')
            if toolbar:
                toolbar.tool_action = self._on_tool_action

                toolbar.add_tool(
                    text='Mode: none',
                    icon='checkbox-marked-outline',
                    tool_id='mode',
                    auto_translate=False,
                )
                toolbar.add_tool(
                    text='Clear',
                    icon='delete-outline',
                    tool_id='clear',
                    auto_translate=False,
                )
                toolbar.add_widget(StyledBoxLayout(style='', size_x='fill'))
                toolbar.add_tool(
                    text='Theme: Light',
                    icon='theme-light-dark',
                    tool_id='theme',
                    auto_translate=False,
                )

    def _on_tool_action(self, tool_id):
        if tool_id == 'mode':
            self._cycle_mode()
        elif tool_id == 'clear':
            self._clear_selection()
        elif tool_id == 'theme':
            self._toggle_theme()

    def _toggle_theme(self):
        self._theme_mode = 'dark' if self._theme_mode == 'light' else 'light'
        UI.apply_theme(Theme(seed='#6750A4', mode=self._theme_mode))
        if self.root and hasattr(self.root, 'ids'):
            toolbar = self.root.ids.get('toolbar')
            if toolbar:
                for child in toolbar.children:
                    if getattr(child, 'tool_id', None) == 'theme':
                        child.text = f'Theme: {self._theme_mode.capitalize()}'
                        break

    def _on_click(self, item):
        item.is_checked = not item.is_checked
        self.log_text = f'Click: {item.text}'

        for data_item in self.adapter.items:
            if data_item.get('value') == item.value:
                data_item['checked'] = item.is_checked
                break

    def _on_selection(self, selection):
        self.log_text = f'Selection: {selection}'

    def _cycle_mode(self):
        self._mode_index = (self._mode_index + 1) % len(self._modes)
        mode = self._modes[self._mode_index]
        self.adapter.clear_selection()
        self.adapter.selection_mode = mode

        if self.root and hasattr(self.root, 'ids'):
            toolbar = self.root.ids.get('toolbar')
            if toolbar:
                for child in toolbar.children:
                    if getattr(child, 'tool_id', None) == 'mode':
                        child.text = f'Mode: {mode}'
                        break

        self.log_text = f'Mode: {mode}'

    def _clear_selection(self):
        self.adapter.clear_selection()
        self.log_text = 'Selection cleared'


if __name__ == '__main__':
    RecycleKVDemoApp().run()
