"""
Demo: StyledRecycleListAdapter with custom factory and binder + StyledToolBar
using StyledCheckBox, StyledWidgetMixin, and StyledLabel.
"""
from __future__ import annotations

from kivy.app import App
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ObjectProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout

from ui_kit import (
    UI,
    Theme,
    StyledBoxLayout,
    StyledCheckBox,
    StyledIcon,
    StyledLabel,
    StyledRecycleView,
)
from ui_kit.mixins.styled_widget_mixin import StyledWidgetMixin
from ui_kit.widgets.recycle.styled_recycle_list_adapter import (
    StyledRecycleListAdapter,
)
from ui_kit.widgets.styled_tool_bar import StyledToolBar


# ------------------------------------------------------------------ #
#  PassiveStyledCheckBox — не перехватывает клики, только отображает
# ------------------------------------------------------------------ #
class PassiveStyledCheckBox(StyledCheckBox):
    def on_touch_down(self, touch):
        return False

    def on_touch_up(self, touch):
        return False


# ------------------------------------------------------------------ #
#  1. Custom widget (ButtonBehavior + StyledWidgetMixin + BoxLayout)
# ------------------------------------------------------------------ #
class CustomTaskRow(ButtonBehavior, StyledWidgetMixin, BoxLayout):
    """A custom themed row: StyledCheckBox + StyledIcon + title + subtitle."""

    # --- Properties required by StyledRecycleListAdapter ---
    value = ObjectProperty(None, allownone=True)
    item_id = StringProperty('')
    selected = BooleanProperty(False)
    selectable = BooleanProperty(True)
    auto_select_on_click = BooleanProperty(True)

    # --- Custom properties ---
    text = StringProperty('')
    secondary_text = StringProperty('')
    icon = StringProperty('')
    checked = BooleanProperty(False)

    def __init__(self, theme=None, **kwargs):
        self._theme_is_explicit = theme is not None
        kwargs.setdefault('style', 'list-item')
        kwargs.setdefault('orientation', 'horizontal')
        kwargs.setdefault('size_hint', (None, None))
        kwargs.setdefault('padding', [dp(16), dp(8), dp(16), dp(8)])
        kwargs.setdefault('spacing', dp(12))
        kwargs.setdefault('track_hover', True)
        kwargs.setdefault('allow_ripple', True)
        explicit = {k: v for k, v in kwargs.items() if k != 'style'}

        super().__init__(**kwargs)

        # Passive StyledCheckBox (клик обрабатывает строка целиком)
        self._checkbox = PassiveStyledCheckBox(
            size_hint=(None, None),
            size=(dp(24), dp(24)),
            pos_hint={'center_y': 0.5},
            checked=self.checked,
        )
        self.add_widget(self._checkbox)

        # Icon (из TTF-шрифта, цвет из темы)
        self._icon_widget = StyledIcon(
            icon_size=dp(24),
            size_hint=(None, None),
            width=0,
            height=0,
            opacity=0,
            pos_hint={'center_y': 0.5},
            role='on_surface_variant',
        )
        self.add_widget(self._icon_widget)

        # Text column
        text_col = BoxLayout(
            orientation='vertical',
            size_hint=(1, 1),
            spacing=dp(2),
        )
        self._title = StyledLabel(
            text=self.text,
            style='body-large',
            auto_translate=False,
            halign='left',
            valign='bottom',
            size_hint_y=0.55,
        )
        self._subtitle = StyledLabel(
            text=self.secondary_text,
            style='body-small',
            auto_translate=False,
            halign='left',
            valign='top',
            size_hint_y=0.45,
        )
        text_col.bind(width=self._sync_text_width)
        text_col.add_widget(self._title)
        text_col.add_widget(self._subtitle)
        self.add_widget(text_col)

        self._init_style(theme, explicit)

        # Bind updates
        self.bind(text=self._update_labels)
        self.bind(secondary_text=self._update_labels)
        self.bind(icon=self._update_icon)
        self.bind(checked=lambda inst, val: setattr(self._checkbox, 'checked', bool(val)))

        self._update_icon()

    def _sync_text_width(self, _col, width: float) -> None:
        w = max(0.0, width)
        self._title.text_size = (w, None)
        self._subtitle.text_size = (w, None)

    def _update_labels(self, *a):
        self._title.text = self.text
        self._subtitle.text = self.secondary_text

    def _update_icon(self, *a):
        if self.icon:
            self._icon_widget.asset = self.icon
            self._icon_widget.opacity = 1
            self._icon_widget.width = dp(24)
            self._icon_widget.height = dp(24)
        else:
            self._icon_widget.asset = ''
            self._icon_widget.opacity = 0
            self._icon_widget.width = 0
            self._icon_widget.height = 0


# ------------------------------------------------------------------ #
#  2. Factory and binder
# ------------------------------------------------------------------ #
def task_factory():
    return CustomTaskRow(auto_translate=False)


def task_binder(view, index, item):
    view.text = item.get('text', '')
    view.secondary_text = item.get('secondary_text', '')
    view.icon = item.get('icon', '')
    view.checked = bool(item.get('checked', False))
    view.value = item.get('value', None)
    view.item_id = str(item.get('item_id', item.get('value', f'item-{index}')))
    view.selected = bool(item.get('_selected', False))

# ------------------------------------------------------------------ #
#  3. Demo App
# ------------------------------------------------------------------ #
class CustomFactoryDemoApp(App):
    def build(self):
        self._theme_mode = 'light'
        UI.apply_theme(Theme(seed='#6750A4', mode=self._theme_mode))

        self._mode_index = 1
        self._modes = ['none', 'single', 'single-toggle', 'multiple']
        self._log_lines = []

        root = StyledBoxLayout(
            orientation='vertical',
            style='panel',
            padding=dp(12),
            spacing=dp(8),
            size_hint=(1, 1),
        )

        # --- Toolbar ---
        self.toolbar = StyledToolBar(tool_action=self._on_tool_action)
        self.toolbar.add_tool(
            text=f'Mode: {self._modes[self._mode_index]}',
            icon='checkbox-marked-outline',
            tool_id='mode',
            auto_translate=False,
        )
        self.toolbar.add_tool(
            text='Clear selection',
            icon='delete-outline',
            tool_id='clear',
            auto_translate=False,
        )
        self.toolbar.add_widget(StyledBoxLayout(style='', size_x='fill'))
        self.toolbar.add_tool(
            text='Theme: Light',
            icon='theme-light-dark',
            tool_id='theme',
            auto_translate=False,
        )
        root.add_widget(self.toolbar)

        # --- Log ---
        self.log_label = StyledLabel(
            text='',
            style='body-medium',
            auto_translate=False,
            size_hint_y=None,
            height=dp(88),
            halign='left',
            valign='top',
        )
        self.log_label.bind(
            width=lambda inst, w: setattr(inst, 'text_size', (w, None)),
        )
        root.add_widget(self.log_label)

        # --- Adapter & RecycleView ---
        self.adapter = StyledRecycleListAdapter(
            self._generate_tasks(),
            item_factory=task_factory,
            item_binder=task_binder,
            selection_mode=self._modes[self._mode_index],
            auto_translate=False,
            on_click_item=self._on_click,
            on_change_selection=self._on_selection,
        )
        self.rv = StyledRecycleView(
            adapter=self.adapter,
            padding_x=dp(12),
            spacing=dp(4),
        )
        root.add_widget(self.rv)

        self._log('demo ready')
        return root

    # ------------------------------------------------------------------ #
    #  Data (иконки — имена глифов MDI)
    # ------------------------------------------------------------------ #
    def _generate_tasks(self):
        icons = ['check-circle', 'folder', 'file-outline', 'cog', 'star']
        tasks = []
        for i in range(100):
            tasks.append({
                'text': f'Task #{i}',
                'secondary_text': f'Description for task {i}',
                'icon': icons[i % len(icons)],
                'value': i,
                'item_id': f'task-{i}',
                'checked': i % 3 == 0,
            })
        return tasks

    # ------------------------------------------------------------------ #
    #  Callbacks
    # ------------------------------------------------------------------ #
    def _on_click(self, item):
        item.checked = not item.checked
        self._log(f'CLICK: id={item.item_id}, checked={item.checked}')

        for data_item in self.adapter.items:
            if data_item.get('value') == item.value:
                data_item['checked'] = item.checked
                break

    def _on_selection(self, selection):
        self._log(f'SELECTION: {selection}')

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
        for child in self.toolbar.children:
            if getattr(child, 'tool_id', None) == 'theme':
                child.text = f'Theme: {self._theme_mode.capitalize()}'
                break

    def _cycle_mode(self):
        self._mode_index = (self._mode_index + 1) % len(self._modes)
        mode = self._modes[self._mode_index]
        self.adapter.clear_selection()
        self.adapter.selection_mode = mode

        for child in self.toolbar.children:
            if getattr(child, 'tool_id', None) == 'mode':
                child.text = f'Mode: {mode}'
                break

        self._log(f'MODE -> {mode}')

    def _clear_selection(self):
        self.adapter.clear_selection()
        self._log('SELECTION cleared by button')

    # ------------------------------------------------------------------ #
    #  Log
    # ------------------------------------------------------------------ #
    def _log(self, msg):
        print(f'[CustomFactory] {msg}')
        self._log_lines.append(msg)
        if len(self._log_lines) > 5:
            self._log_lines = self._log_lines[-5:]
        self.log_label.text = '\n'.join(self._log_lines)


if __name__ == '__main__':
    CustomFactoryDemoApp().run()
