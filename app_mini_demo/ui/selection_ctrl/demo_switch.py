from kivy.uix.accordion import Widget
"""
Demo: StyledSwitch (Material Design 3 toggle switch).

Demonstrates:
- Real-time light/dark theme switching via UI.apply_theme().
- Standard M3 switch (52dp x 32dp) with smooth thumb animation.
- Custom compact switch sizing using string metric units ('44dp', '26dp', '14sp').
- Disabled states (both checked and unchecked) following M3 opacity rules.
"""
from kivy.app import App
from kivy.metrics import dp

from ui_kit import UI, Theme, StyledBoxLayout, StyledLabel, StyledDivider
from ui_kit.widgets.styled_switch import StyledSwitch


class SwitchDemoApp(App):
    def build(self):
        self._seed = '#6750A4'
        UI.apply_theme(Theme(seed=self._seed, mode='light'))

        root = StyledBoxLayout(
            orientation='vertical',
            style='',
            padding='24dp',
            spacing='16dp',
            size_hint=(1, 1),
        )

        root.add_widget(StyledLabel(
            text='StyledSwitch (Material 3) Demo',
            style='title',
            size_hint_y=None,
            height=dp(36),
        ))

        # 1. Theme toggle switch (switches between light and dark themes live)
        self.sw_dark_mode = StyledSwitch(
            text='Dark theme mode',
            checked=False,
        )
        self.sw_dark_mode.bind(checked=self._on_dark_mode_toggled)

        # 2. Standard M3 switch initialized in the ON state
        self.sw_wifi = StyledSwitch(
            text='Wi-Fi connection',
            checked=True,
        )
        self.sw_wifi.bind(checked=self._on_switch_log)

        # 3. Compact switch using explicit dp/sp metric strings
        self.sw_compact = StyledSwitch(
            text='Compact switch (44dp x 26dp)',
            checked=True,
            track_width='44dp',
            track_height='26dp',
            font_size='14sp',
        )
        self.sw_compact.bind(checked=self._on_switch_log)

        # 4. Disabled switches (both ON and OFF states)
        self.sw_disabled_on = StyledSwitch(
            text='Disabled (ON)',
            checked=True,
            disabled=True,
        )
        self.sw_disabled_off = StyledSwitch(
            text='Disabled (OFF)',
            checked=False,
            disabled=True,
        )

        root.add_widget(self.sw_dark_mode)
        root.add_widget(self.sw_wifi)
        root.add_widget(self.sw_compact)
        root.add_widget(StyledDivider(inset_left=0, inset_right=0))
        root.add_widget(self.sw_disabled_on)
        root.add_widget(self.sw_disabled_off)
        root.add_widget(StyledDivider(inset_left=0, inset_right=0))

        self.status_label = StyledLabel(
            text='Toggle any switch to test animation and theme',
            style='body-medium',
            size_hint_y=None,
            height=dp(32),
        )
        root.add_widget(self.status_label)
        
        return root

    def _on_dark_mode_toggled(self, instance, value: bool):
        mode = 'dark' if value else 'light'
        UI.apply_theme(Theme(seed=self._seed, mode=mode))
        self.status_label.text = f'Theme switched to: {mode}'

    def _on_switch_log(self, instance, value: bool):
        self.status_label.text = f'Switch "{instance.text}" -> checked={value}'


if __name__ == '__main__':
    SwitchDemoApp().run()
