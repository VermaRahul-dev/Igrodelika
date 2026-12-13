from kivy.app import App
from kivy.metrics import dp

from ui_kit import UI, Theme, StyledBoxLayout, StyledLabel, StyledDivider
from ui_kit.widgets.styled_selection_ctrl import StyledCheckBox, StyledRadioButton


class SelectionControlsDemoApp(App):
    def build(self):
        self._seed = '#6750A4'
        UI.apply_theme(Theme(seed=self._seed, mode='light'))

        root = StyledBoxLayout(
            orientation='vertical',
            style='',
            padding='24dp',
            spacing='14dp',
            size_hint=(1, 1),
        )

        # --- Секция 1: StyledCheckBox ---
        root.add_widget(StyledLabel(
            text='StyledCheckBox Demo',
            style='title',
            size_hint_y=None,
            height=dp(32),
        ))

        self.cb_notifications = StyledCheckBox(
            text='Enable push notifications',
            checked=True,
        )
        self.cb_notifications.bind(checked=self._on_state_log)

        self.cb_autosave = StyledCheckBox(
            text='Auto-save documents every 5 minutes',
            checked=False,
        )
        self.cb_autosave.bind(checked=self._on_state_log)

        self.cb_disabled = StyledCheckBox(
            text='Disabled checked option',
            checked=True,
            disabled=True,
        )

        root.add_widget(self.cb_notifications)
        root.add_widget(self.cb_autosave)
        root.add_widget(self.cb_disabled)

        root.add_widget(StyledDivider(inset_left=0, inset_right=0))

        # --- Секция 2: StyledRadioButton (группа) ---
        root.add_widget(StyledLabel(
            text='StyledRadioButton Group (Theme Mode)',
            style='title',
            size_hint_y=None,
            height=dp(32),
        ))

        self.rb_light = StyledRadioButton(
            text='Light mode',
            group='theme_mode',
            checked=True,
        )
        self.rb_dark = StyledRadioButton(
            text='Dark mode',
            group='theme_mode',
            checked=False,
        )
        self.rb_disabled = StyledRadioButton(
            text='Disabled radio option',
            group='theme_mode',
            disabled=True,
        )

        self.rb_light.bind(checked=self._on_theme_radio)
        self.rb_dark.bind(checked=self._on_theme_radio)

        root.add_widget(self.rb_light)
        root.add_widget(self.rb_dark)
        root.add_widget(self.rb_disabled)

        root.add_widget(StyledDivider(inset_left=0, inset_right=0))

        # --- Строка статуса ---
        self.status_label = StyledLabel(
            text='Click any checkbox or radio button',
            style='body-medium',
            size_hint_y=None,
            height=dp(32),
        )
        root.add_widget(self.status_label)

        return root

    def _on_state_log(self, instance, value: bool):
        self.status_label.text = f'CheckBox "{instance.text}" -> checked={value}'

    def _on_theme_radio(self, instance, value: bool):
        if not value:
            return
        mode = 'dark' if instance is self.rb_dark else 'light'
        UI.apply_theme(Theme(seed=self._seed, mode=mode))
        self.status_label.text = f'Radio selected: "{instance.text}" (theme={mode})'


if __name__ == '__main__':
    SelectionControlsDemoApp().run()
