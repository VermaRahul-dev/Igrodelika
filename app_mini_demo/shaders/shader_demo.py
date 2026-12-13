from pathlib import Path
from kivy.app import App

from kivy.metrics import dp

from asset_kit.manager.asset_manager import AssetManager
from ui_kit import StyledBoxLayout, StyledButton, StyledLabel


class StyledShaderShowcase(StyledBoxLayout):
    def __init__(self, **kwargs):
        super().__init__(
            orientation='vertical',
            style='',
            size_x='fill',
            size_y='fill',
            padding='24dp',
            spacing='18dp',
            # Космический шейдер на весь задний фон корневого контейнера
            background_shader='starfield',
            background_color=(1.0, 1.0, 1.0, 1.0),
            **kwargs,
        )

        # Заголовок поверх космического фона
        self.add_widget(StyledLabel(
            text='Демо: StyledBoxLayout с фоновым шейдером',
            style='headline-small',
            halign='center',
            size_x='fill',
            size_y='auto',
        ))

        # Карточка-контейнер со вторым шейдером ('radar_grid'), скруглением и рамкой
        self.radar_card = StyledBoxLayout(
            orientation='vertical',
            style='',
            size_x='fill',
            size_y='fill',
            padding='20dp',
            spacing='12dp',
            background_shader='radar_grid',
            background_color=(0.12, 0.16, 0.22, 0.92),
            border_color=(0.35, 0.75, 1.0, 0.75),
            border_width='2dp',
            border_radius='16dp',
        )

        self.radar_card.add_widget(StyledLabel(
            text='Карточка со скруглёнными углами (border_radius) и рамкой',
            color = "white",
            style='title-medium',
            halign='center',
            size_x='fill',
            size_y='auto',
        ))

        self.radar_card.add_widget(StyledLabel(
            text='Шейдер рисуется в _draw_before_group и не конфликтует ни с рамкой, ни с кнопками.',
            color = "white",
            style='body-medium',
            halign='center',
            size_x='fill',
            size_y='auto',
        ))

        # Кнопки переключения шейдера карточки на лету
        btn_row = StyledBoxLayout(
            orientation='horizontal',
            style='',
            size_x='fill',
            size_y='auto',
            spacing='12dp',
        )
        btn_row.add_widget(StyledButton(
            text='Шейдер: Radar Grid',
            style='button',
            size_x='fill',
            size_y=dp(44),
            on_release=lambda *_: self._set_card_shader('radar_grid', (0.12, 0.16, 0.22, 0.92)),
        ))
        btn_row.add_widget(StyledButton(
            text='Шейдер: Starfield',
            style='tonal-button',
            size_x='fill',
            size_y=dp(44),
            on_release=lambda *_: self._set_card_shader('starfield', (0.8, 0.95, 1.0, 0.95)),
        ))
        btn_row.add_widget(StyledButton(
            text='Без шейдера (цвет)',
            style='outlined-button',
            size_x='fill',
            size_y=dp(44),
            on_release=lambda *_: self._set_card_shader('', (0.18, 0.22, 0.28, 0.95)),
        ))

        self.radar_card.add_widget(btn_row)
        self.add_widget(self.radar_card)

      

    def _set_card_shader(self, shader_name: str, bg_rgba: tuple[float, ...]) -> None:
        self.radar_card.background_shader = shader_name
        self.radar_card.background_color = bg_rgba

    def _tick_shaders(self, dt: float) -> None:
        self.update_shader_time(dt)
        self.radar_card.update_shader_time(dt)


class StyledShaderDemoApp(App):
    def build(self):
        assets = AssetManager.default()
        return StyledShaderShowcase()


if __name__ == '__main__':
    StyledShaderDemoApp().run()
