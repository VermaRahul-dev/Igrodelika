"""
Demo: StyledSlider and StyledProgressBar (Material Design 3).

Demonstrates:
- Continuous slider linked live to a determinate progress bar and value label.
- Discrete stepped slider (step=10) with custom track height.
- Indeterminate animated progress bar toggle.
- Live light/dark theme compatibility and disabled states.
"""
from kivy.app import App
from kivy.metrics import dp

from ui_kit import UI, Theme, StyledBoxLayout, StyledLabel, StyledDivider
from ui_kit.widgets.styled_progress_bar import StyledProgressBar
from ui_kit.widgets.styled_slider import StyledSlider
from ui_kit.widgets.styled_switch import StyledSwitch


class SliderAndProgressDemoApp(App):
    def build(self):
        self._seed = '#6750A4'
        UI.apply_theme(Theme(seed=self._seed, mode='light'))

        root = StyledBoxLayout(
            orientation='vertical',
            justify='start',
            style='',
            padding='24dp',
            spacing='14dp',
            size_hint=(1, 1),
        )

        root.add_widget(StyledLabel(
            text='StyledSlider & StyledProgressBar Demo',
            style='title',
            size_hint_y=None,
            height=dp(36),
        ))

        # 1. Continuous slider linked to a determinate progress bar
        self.lbl_val = StyledLabel(
            text='Progress: 35%',
            style='body-medium',
            size_hint_y=None,
            height=dp(24),
        )
        self.slider_main = StyledSlider(min_value=0, max_value=100, value=35)
        self.progress_main = StyledProgressBar(max_value=100, value=35, track_height='6dp')

        self.slider_main.bind(value=self._on_main_slider)

        root.add_widget(self.lbl_val)
        root.add_widget(self.slider_main)
        root.add_widget(self.progress_main)

        root.add_widget(StyledDivider(inset_left=0, inset_right=0))

        # 2. Discrete stepped slider (step=10)
        self.lbl_step = StyledLabel(
            text='Discrete step (10): 50',
            style='body-medium',
            size_hint_y=None,
            height=dp(24),
        )
        self.slider_step = StyledSlider(min_value=0, max_value=100, value=50, step=10)
        self.slider_step.bind(
            value=lambda inst, v: setattr(self.lbl_step, 'text', f'Discrete step (10): {int(v)}')
        )
        root.add_widget(self.lbl_step)
        root.add_widget(self.slider_step)

        root.add_widget(StyledDivider(inset_left=0, inset_right=0))

        # 3. Indeterminate animated progress bar and theme switch
        self.progress_indet = StyledProgressBar(indeterminate=True, track_height='4dp')
        self.sw_indet = StyledSwitch(text='Animate indeterminate bar', checked=True)
        self.sw_indet.bind(checked=lambda inst, v: setattr(self.progress_indet, 'indeterminate', v))

        self.sw_theme = StyledSwitch(text='Dark mode', checked=False)
        self.sw_theme.bind(
            checked=lambda inst, v: UI.apply_theme(Theme(seed=self._seed, mode='dark' if v else 'light'))
        )

        root.add_widget(self.sw_indet)
        root.add_widget(self.progress_indet)
        root.add_widget(self.sw_theme)

        # 4. Disabled states
        root.add_widget(StyledSlider(value=60, disabled=True))
        root.add_widget(StyledProgressBar(value=60, disabled=True))

        return root

    def _on_main_slider(self, instance, val: float):
        self.progress_main.value = val
        self.lbl_val.text = f'Progress: {int(round(val))}%'


if __name__ == '__main__':
    SliderAndProgressDemoApp().run()
