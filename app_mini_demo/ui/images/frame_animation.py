"""
Demo: StyledImage frame animation driven by an external Clock timer.
"""
from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp

from ui_kit import UI, Theme, StyledBoxLayout, StyledButton, StyledLabel
from ui_kit.widgets.styled_image import StyledImage


class DuckAnimationDemoApp(App):
    def build(self):
        UI.apply_theme(Theme(seed='#6750A4', mode='light'))

        root = StyledBoxLayout(
            orientation='vertical',
            justify='center',
            align_items='center',
            style='',
            padding='24dp',
            spacing='16dp',
        )

        root.add_widget(StyledLabel(
            text='StyledImage External Timer Demo',
            style='title',
            halign='center',
            size_hint=(1, None),
            height=dp(32),
        ))

        # Создаём спрайт утки: грузит resources/images/duck1.png и duck2.png
        self.duck = StyledImage(
            frames=['duck1', 'duck2'],
            frame_duration=0.25,
            loop_count=0,
            playing=True,
            size_hint=(None, None),
            size=(dp(140), dp(140)),
            border_width='2dp',
            border_radius='16dp',
        )
        root.add_widget(self.duck)

        # Панель управления анимацией и состоянием selected
        controls = StyledBoxLayout(
            orientation='horizontal',
            justify='center',
            align_items='center',
            style='',
            spacing='12dp',
            size_hint=(1, None),
            height=dp(44),
        )

        self.toggle_btn = StyledButton(
            text='Pause',
            style='tonal-button',
            padding=('16dp', '8dp'),
            on_release=self._toggle_play,
        )
        controls.add_widget(self.toggle_btn)

        controls.add_widget(StyledButton(
            text='Fast (0.1s)',
            style='outlined-button',
            padding=('16dp', '8dp'),
            on_release=lambda *a: setattr(self.duck, 'frame_duration', 0.1),
        ))

        controls.add_widget(StyledButton(
            text='Normal (0.25s)',
            style='outlined-button',
            padding=('16dp', '8dp'),
            on_release=lambda *a: setattr(self.duck, 'frame_duration', 0.25),
        ))

        controls.add_widget(StyledButton(
            text='Select Unit',
            style='outlined-button',
            padding=('16dp', '8dp'),
            on_release=self._toggle_select,
        ))

        root.add_widget(controls)

        # Внешний игровой цикл (60 FPS), который двигает кадры анимации
        Clock.schedule_interval(self._game_loop, 1.0 / 60.0)

        return root

    def _game_loop(self, dt: float):
        # Вызываем update(dt) у спрайта; если игра на паузе — анимация замрёт
        self.duck.update(dt)

    def _toggle_play(self, *a):
        if self.duck.playing:
            self.duck.stop(reset_to_first=False)
            self.toggle_btn.text = 'Play'
        else:
            self.duck.play(restart=False)
            self.toggle_btn.text = 'Pause'

    def _toggle_select(self, *a):
        # Проверка подсветки выделенного юнита через StyledWidgetMixin
        self.duck.selected = not self.duck.selected


if __name__ == '__main__':
    DuckAnimationDemoApp().run()
