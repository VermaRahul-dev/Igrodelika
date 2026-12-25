from __future__ import annotations

from kivy.app import App

from backend.kivy.kivy_impl import get_kivy_engine
from input_kit.state import InputState
from ui_kit.game.g3d.scene3d_view import Scene3dView


class SkyDemoApp(App):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.view: Scene3dView | None = None
        self._wind_scale: float = 1.0

    def build(self) -> Scene3dView:
        get_kivy_engine()
        self.view = Scene3dView(
            manifest='sky_demo',
            follow_entity_id='player',
            camera_mode='first_person',
            control_preset='character',
            input_handler=self._on_extra_input,
        )
        if self.view.world is not None:
            player = self.view.world.entities.get('player')
            self.view.controller.watch_targets = [player, None]

        print(
            '\n[SkyDemo Controls]\n'
            '  Tab           : Переключить камеру: Из глаз (Player) <-> Свободный полёт\n'
            '  1 / 2 / 3 / 4 : Утро / День / Вечер / Ночь\n'
            '  T             : Вкл/выкл авто-течение времени суток\n'
            '  5 / 6         : Режим: лёгкие ОБЛАКА / грозовые ТУЧИ\n'
            '  7 / 8 / 9 / 0 : Погода: Ясно / Переменная / Пасмурно / Шторм\n'
            '  [ / ]         : Уменьшить / увеличить покрытие и плотность облаков\n'
            '  - / =         : Замедлить / ускорить ветер (движение облаков)\n'
            '  R             : Развернуть направление ветра\n'
        )
        return self.view

    def _get_sky(self):
        if self.view is None or self.view.world is None:
            return None
        return self.view.world.entities.get('sky')

    def _on_extra_input(self, dt: float, state: InputState) -> None:
        sky = self._get_sky()
        if sky is None:
            return

        # 1..4 — пресеты времени суток
        if state.is_key_just_pressed('1'):
            sky.set_time('morning')
            print('[Sky] Время: Утро')
        elif state.is_key_just_pressed('2'):
            sky.set_time('day')
            print('[Sky] Время: День')
        elif state.is_key_just_pressed('3'):
            sky.set_time('evening')
            print('[Sky] Время: Вечер')
        elif state.is_key_just_pressed('4'):
            sky.set_time('night')
            print('[Sky] Время: Ночь')

        # T — пауза / ускоренный суточный цикл
        if state.is_key_just_pressed('t'):
            sky.cycle.time_scale = 0.8 if sky.cycle.time_scale == 0.0 else 0.0
            print(f'[Sky] Авто-ход времени: {sky.cycle.time_scale}')

        # 5 / 6 — режим облака <-> грозовые тучи
        if state.is_key_just_pressed('5'):
            sky.set_cloud_mode('clouds')
            print('[Sky] Режим: Лёгкие облака')
        elif state.is_key_just_pressed('6'):
            sky.set_cloud_mode('storm')
            print('[Sky] Режим: Грозовые тучи')

        # 7..0 — погодные пресеты
        if state.is_key_just_pressed('7'):
            sky.set_weather('clear')
        elif state.is_key_just_pressed('8'):
            sky.set_weather('partly_cloudy')
        elif state.is_key_just_pressed('9'):
            sky.set_weather('overcast')
        elif state.is_key_just_pressed('0'):
            sky.set_weather('storm')

        # [ и ] — плавная регулировка покрытия и плотности при удержании
        cov_delta = 0.0
        if state.is_key_down('['):
            cov_delta -= 0.45 * dt
        if state.is_key_down(']'):
            cov_delta += 0.45 * dt
        if cov_delta != 0.0:
            new_cov = max(0.0, min(1.0, sky.cycle.cloud_coverage + cov_delta))
            new_den = max(0.15, min(1.0, 0.25 + new_cov * 0.75))
            sky.set_weather(new_cov, density=new_den, smooth=False)

        # - и = — скорость ветра, R — смена направления ветра
        wx, wz = sky.cycle.wind_speed
        if state.is_key_just_pressed('-'):
            sky.set_wind(wx * 0.6, wz * 0.6)
            print(f'[Sky] Ветер замедлен: {sky.cycle.wind_speed}')
        elif state.is_key_just_pressed('='):
            # Если ветер был почти нулевым, задаём базовый вектор
            if abs(wx) < 1e-4 and abs(wz) < 1e-4:
                sky.set_wind(0.015, 0.008)
            else:
                sky.set_wind(wx * 1.5, wz * 1.5)
            print(f'[Sky] Ветер ускорен: {sky.cycle.wind_speed}')
        elif state.is_key_just_pressed('r'):
            sky.set_wind(-wx, -wz)
            print(f'[Sky] Направление ветра изменено: {sky.cycle.wind_speed}')


if __name__ == '__main__':
    SkyDemoApp().run()
