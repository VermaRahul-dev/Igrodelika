"""
Demo: StyledList with custom factory, binder, and StyledCheckBox.
"""
from kivy.app import App
from kivy.graphics import Color, Line
from kivy.metrics import dp
from kivy.properties import BooleanProperty, NumericProperty, ObjectProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

from ui_kit import (
    UI, Theme, StyledLabel, StyledBoxLayout,
    StyledList, StyledIcon,
)
from ui_kit.mixins.auto_size_mixin import AutoSizeMixin
from ui_kit.widgets.styled_selection_ctrl import StyledCheckBox


# ------------------------------------------------------------------ #
#  PassiveStyledCheckBox — не перехватывает клик, только отображает
# ------------------------------------------------------------------ #
class PassiveStyledCheckBox(StyledCheckBox):
    def on_touch_down(self, touch):
        return False

    def on_touch_up(self, touch):
        return False


# ------------------------------------------------------------------ #
#  1. Custom widget
# ------------------------------------------------------------------ #
class CustomTaskRow(ButtonBehavior, AutoSizeMixin, BoxLayout):
    """A custom row: passive StyledCheckBox + icon + title + subtitle."""

    value = ObjectProperty(None, allownone=True)
    selected = BooleanProperty(False)
    selectable = BooleanProperty(True)
    auto_select_on_click = BooleanProperty(True)

    show_separator = BooleanProperty(False)
    separator_inset = NumericProperty(0)

    text = StringProperty('')
    secondary_text = StringProperty('')
    icon = StringProperty('')
    checked = BooleanProperty(False)

    def __init__(self, **kwargs):
        kwargs.setdefault('orientation', 'horizontal')
        kwargs.setdefault('size_hint_y', None)
        kwargs.setdefault('size_hint_x', 1)
        kwargs.setdefault('padding', [dp(16), dp(8), dp(16), dp(8)])
        kwargs.setdefault('spacing', dp(8))
        kwargs.setdefault('auto_size_y', True)
        super().__init__(**kwargs)

        # Пассивный StyledCheckBox (не перехватывает клик, красиво рисуется в цветах темы)
        self._checkbox = PassiveStyledCheckBox(
            checked=self.checked,
            pos_hint={'center_y': 0.5},
            padding=0,
        )
        self.add_widget(self._checkbox)

        # Icon (из MDI или папки icons)
        self._icon_widget = StyledIcon(
            icon_size=dp(24),
            size_hint=(None, None),
            width=dp(24),
            height=dp(24),
            pos_hint={'center_y': 0.5},
            role='on_surface_variant',
        )
        self.add_widget(self._icon_widget)

        # Text column
        text_col = BoxLayout(
            orientation='vertical',
            size_hint=(1, 1),
            spacing=0,
        )
        self._title = Label(
            text=self.text,
            halign='left',
            valign='bottom',
            size_hint_y=0.6,
            color=(0.1, 0.1, 0.1, 1),
        )
        self._subtitle = Label(
            text=self.secondary_text,
            halign='left',
            valign='top',
            size_hint_y=0.4,
            color=(0.4, 0.4, 0.4, 1),
        )

        text_col.bind(width=self._update_text_size)

        text_col.add_widget(self._title)
        text_col.add_widget(self._subtitle)
        self.add_widget(text_col)

        self.bind(
            text=self._update_labels,
            secondary_text=self._update_labels,
            icon=self._update_icon,
            checked=lambda inst, val: setattr(self._checkbox, 'checked', val),
            pos=self._draw_separator,
            size=self._draw_separator,
            show_separator=self._draw_separator,
            separator_inset=self._draw_separator,
        )

        self.activate_auto_size()

    def _draw_separator(self, *a):
        self.canvas.after.clear()
        if not self.show_separator:
            return
        line_w = max(1.0, dp(1))
        y = self.y + line_w * 0.5
        with self.canvas.after:
            Color(0.8, 0.8, 0.8, 1)
            Line(
                points=[
                    self.x + self.separator_inset, y,
                    self.x + self.width - self.separator_inset, y,
                ],
                width=line_w,
            )

    # --- Ключевой метод: клик по всей строке переключает checked ---
    def on_release(self):
        self.checked = not self.checked

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        return False

    def on_touch_up(self, touch):
        if self.collide_point(*touch.pos):
            return super().on_touch_up(touch)
        return False

    def _update_text_size(self, instance, width):
        if self._title:
            self._title.text_size = (width, None)
        if self._subtitle:
            self._subtitle.text_size = (width, None)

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

    def _measure_content(self):
        th1 = self._title.texture_size[1] if self._title else 0
        th2 = self._subtitle.texture_size[1] if (self._subtitle and self.secondary_text) else 0
        text_h = max(th1, dp(20)) + (max(th2, dp(16)) if self.secondary_text else 0)
        icon_h = dp(24)
        content_h = max(icon_h, text_h)
        l, t, r, b = self.padding
        return (0, max(dp(48), content_h + t + b))

    def _subscribe_content(self):
        self.bind(
            text=self._on_content_changed,
            secondary_text=self._on_content_changed,
            icon=self._on_content_changed,
            padding=self._on_content_changed,
        )
        if self._title:
            self._title.bind(texture_size=self._on_content_changed)
        if self._subtitle:
            self._subtitle.bind(texture_size=self._on_content_changed)

    def _unsubscribe_content(self):
        self.unbind(
            text=self._on_content_changed,
            secondary_text=self._on_content_changed,
            icon=self._on_content_changed,
            padding=self._on_content_changed,
        )
        if self._title:
            self._title.unbind(texture_size=self._on_content_changed)
        if self._subtitle:
            self._subtitle.unbind(texture_size=self._on_content_changed)

    def _on_content_changed(self, *a):
        self._update_size()


# ------------------------------------------------------------------ #
#  2. Factory and binder
# ------------------------------------------------------------------ #
def task_factory():
    return CustomTaskRow()


def task_binder(view, data):
    view.text = data.get('text', '')
    view.secondary_text = data.get('secondary_text', '')
    view.icon = data.get('icon', '')
    view.checked = data.get('checked', False)
    view.value = data.get('value', None)
    view.selected = data.get('_selected', False)


# ------------------------------------------------------------------ #
#  3. Demo App
# ------------------------------------------------------------------ #
class CustomListDemoApp(App):
    def build(self):
        UI.apply_theme(Theme(seed='#6750A4', mode='light'))

        root = StyledBoxLayout(
            orientation='vertical',
            style='',
            padding='12dp',
            spacing='8dp',
            size_hint=(1, 1),
        )

        root.add_widget(StyledLabel(
            text='Custom StyledList Demo — StyledCheckBox',
            style='title',
            size_hint_y=None,
            height=dp(40),
        ))

        scroll = ScrollView(size_hint=(1, 1))
        self.list_widget = StyledList(
            item_factory=task_factory,
            item_binder=task_binder,
            selection_mode='single',
            show_separators=True,
            separator_inset='16dp',
            size_hint_y=None,
            on_click_item=self._on_click,
            on_change_selection=self._on_selection,
        )

        icons = ['check-circle', 'folder', 'file-outline', 'cog', 'star']
        for i in range(20):
            self.list_widget.add_item(
                text=f'Task #{i}',
                secondary_text=f'Description for task {i}',
                icon=icons[i % len(icons)],
                value=i,
                item_id=f'task-{i}',
                checked=i % 2 == 0,
            )

        scroll.add_widget(self.list_widget)
        root.add_widget(scroll)

        self.log_label = StyledLabel(
            text='Ready',
            style='body-medium',
            size_hint_y=None,
            height=dp(32),
            halign='left',
            valign='middle',
            color=(0.2, 0.2, 0.2, 1),
            padding=('8dp', 0),
        )
        self.log_label.bind(
            width=lambda inst, w: setattr(inst, 'text_size', (w, None)),
        )
        root.add_widget(self.log_label)

        return root

    def _on_click(self, item):
        self.log_label.text = (
            f'Click: {getattr(item, "text", "?")} '
            f'(checked={item.checked})'
        )

    def _on_selection(self, selection):
        self.log_label.text = f'Selection: {selection}'


if __name__ == '__main__':
    CustomListDemoApp().run()
