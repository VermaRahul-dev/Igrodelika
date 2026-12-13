from kivy.app import App
from kivy.metrics import dp
from kivy.uix.scrollview import ScrollView

from ui_kit import UI, Theme, StyledBoxLayout, StyledLabel, StyledList


class CleanSeparatorsDemoApp(App):
    def build(self):
        UI.apply_theme(Theme(seed='#6750A4', mode='light'))

        root = StyledBoxLayout(
            orientation='vertical',
            style='',
            padding='16dp',
            spacing='12dp',
            size_hint=(1, 1),
        )

        root.add_widget(StyledLabel(
            text='Clean List with Separators (No Border)',
            style='title',
            size_hint_y=None,
            height=dp(36),
        ))

        scroll = ScrollView(size_hint=(1, 1))

        # style='' disables the background and outer border of the list container.
        # Note: Here we manually insert standalone StyledDivider widgets (or any custom
        # separator widget) between items via `add_separator()`, which gives full control
        # over placement (e.g. omitting the line after the last item).
        # If you simply want a bottom line drawn automatically after every item without
        # creating extra widgets, pass `show_separators=True, separator_inset='16dp'`
        # directly to StyledList instead.
        self.list_widget = StyledList(
            style='',
            selection_mode='single',
            size_hint_y=None,
            on_click_item=self._on_click,
        )

        items = [
            ('Wi-Fi', 'Connected to Home_5G', 'wifi'),
            ('Bluetooth', 'On, 2 devices paired', 'bluetooth'),
            ('Notifications', 'Sounds, badges, lock screen', 'bell-outline'),
            ('Display', 'Brightness, dark theme, font size', 'brightness-6'),
            ('About device', 'Model, software version, status', 'information-outline'),
        ]

        for idx, (title, subtitle, icon) in enumerate(items):
            # Remove the default 'list-item' border so only the dividers are visible
            self.list_widget.add_item(
                text=title,
                secondary_text=subtitle,
                icon=icon,
                value=idx,
                border_width=0,
            )
            # Manually insert a StyledDivider between items (skipping the last one)
            if idx < len(items) - 1:
                self.list_widget.add_separator(
                    inset_left=16,
                    inset_right=16,
                    thickness=1,
                )

        scroll.add_widget(self.list_widget)
        root.add_widget(scroll)

        self.status_label = StyledLabel(
            text='Tap any item',
            style='body-medium',
            size_hint_y=None,
            height=dp(32),
        )
        root.add_widget(self.status_label)

        return root

    def _on_click(self, item):
        self.status_label.text = f'Selected: {item.text}'


if __name__ == '__main__':
    CleanSeparatorsDemoApp().run()
