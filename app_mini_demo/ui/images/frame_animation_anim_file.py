"""
Demo: Loading frame animations from a KV-like indented text file (`duck.anim`)
via UIAssetManager / StyledImage and switching clips dynamically.
"""
from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp

from ui_kit import UI, Theme, StyledBoxLayout, StyledButton, StyledLabel
from ui_kit.widgets.styled_image import StyledImage


class DuckFileAnimationDemoApp(App):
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

        self.status_lbl = StyledLabel(
            text='Clip: fly_slow (loaded from resources/animations/duck.anim)',
            style='title',
            halign='center',
            size_hint=(1, None),
            height=dp(32),
        )
        root.add_widget(self.status_lbl)

        self.duck = StyledImage(
            size_hint=(None, None),
            size=(dp(140), dp(140)),
            border_width='2dp',
            border_radius='16dp',
            on_animation_complete=self._on_clip_finished,
        )
        # Загружаем файл duck.anim через UIAssetManager и запускаем клип fly_slow
        self.duck.load_atlas('duck', auto_play='fly_slow')
        root.add_widget(self.duck)

        # Кнопки переключения клипов из файла
        controls = StyledBoxLayout(
            orientation='horizontal',
            justify='center',
            align_items='center',
            style='',
            spacing='12dp',
            size_hint=(1, None),
            height=dp(44),
        )

        controls.add_widget(StyledButton(
            text='Fly Slow (3 FPS)',
            style='tonal-button',
            padding=('16dp', '8dp'),
            on_release=lambda *a: self._switch_clip('fly_slow'),
        ))

        controls.add_widget(StyledButton(
            text='Fly Fast (10 FPS)',
            style='tonal-button',
            padding=('16dp', '8dp'),
            on_release=lambda *a: self._switch_clip('fly_fast'),
        ))

        controls.add_widget(StyledButton(
            text='Flap Once (No Loop)',
            style='outlined-button',
            padding=('16dp', '8dp'),
            on_release=lambda *a: self._switch_clip('flap_once'),
        ))

        root.add_widget(controls)

        Clock.schedule_interval(self._game_loop, 1.0 / 60.0)
        return root

    def _game_loop(self, dt: float):
        self.duck.update(dt)

    def _switch_clip(self, clip_name: str):
        self.duck.play(clip_name, restart=True)
        self.status_lbl.text = f'Active clip: {clip_name}'

    def _on_clip_finished(self, sprite):
        # Срабатывает автоматически, когда одноразовый клип (loop: False) доиграл до конца
        self.status_lbl.text = f'Clip "{sprite.current_clip}" finished!'


if __name__ == '__main__':
    DuckFileAnimationDemoApp().run()
