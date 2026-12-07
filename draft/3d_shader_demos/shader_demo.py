import math
from pathlib import Path
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.widget import Widget
from kivy.graphics import (
    RenderContext, Rectangle, Color, Triangle,
    PushMatrix, PopMatrix, Translate, Rotate
)

from asset_kit.manager.asset_manager import AssetManager


class SpaceShooterDemo(Widget):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.assets = AssetManager.default()
        self.assets.prepend_paths(Path(__file__).resolve().parent)

        # 1. Загружаем шейдер звёздного неба через AssetManager
        sky_shader = self.assets.load_shader('starfield')
        self.sky_canvas = RenderContext(
            use_parent_projection=True,
            use_parent_modelview=True,
            vs=sky_shader.vertex_source,
            fs=sky_shader.fragment_source,
        )
        if not self.sky_canvas.shader.success:
            print('[Shader Demo] Ошибка компиляции шейдера:', self.sky_canvas.shader.log)

        with self.sky_canvas:
            Color(1.0, 1.0, 1.0, 1.0)
            self.bg_rect = Rectangle(pos=self.pos, size=self.size)

        # Добавляем фоновый RenderContext в основной canvas виджета
        self.canvas.add(self.sky_canvas)

        # 2. Состояние корабля и времени
        self.total_time: float = 0.0
        self.ship_x: float = Window.width * 0.5
        self.ship_y: float = 110.0
        self.ship_vx: float = 0.0
        self.ship_tilt: float = 0.0
        self.keys: set[int] = set()

        # 3. Отрисовка условного корабля поверх шейдерного фона
        with self.canvas:
            PushMatrix()
            self.ship_trans = Translate(self.ship_x, self.ship_y, 0.0)
            self.ship_rot = Rotate(angle=0.0, axis=(0.0, 0.0, 1.0))

            # Пламя двигателя
            Color(1.0, 0.45, 0.1, 0.9)
            self.flame_tri = Triangle(points=(-10.0, -24.0, 10.0, -24.0, 0.0, -48.0))

            # Крылья корабля
            Color(0.25, 0.55, 0.95, 1.0)
            Triangle(points=(-34.0, -22.0, 34.0, -22.0, 0.0, 14.0))

            # Основной корпус
            Color(0.85, 0.92, 1.0, 1.0)
            Triangle(points=(-16.0, -26.0, 16.0, -26.0, 0.0, 36.0))

            # Кабина пилота
            Color(0.15, 0.85, 0.95, 1.0)
            Triangle(points=(-7.0, -4.0, 7.0, -4.0, 0.0, 18.0))

            PopMatrix()

        Window.bind(on_key_down=self._on_key_down, on_key_up=self._on_key_up)
        self.bind(pos=self._on_resize, size=self._on_resize)
        Clock.schedule_interval(self.update, 1.0 / 60.0)

    def _on_resize(self, *args):
        self.bg_rect.pos = self.pos
        self.bg_rect.size = self.size
        self.sky_canvas['u_resolution'] = (float(self.width or 1), float(self.height or 1))

    def _on_key_down(self, window, key, scancode, codepoint, modifier):
        self.keys.add(key)

    def _on_key_up(self, window, key, scancode):
        self.keys.discard(key)

    def update(self, dt: float):
        self.total_time += dt

        # Управление влево / вправо (A/D или стрелки Left/Right)
        move_dir = 0.0
        if 97 in self.keys or 276 in self.keys:   # A / Left
            move_dir -= 1.0
        if 100 in self.keys or 275 in self.keys:  # D / Right
            move_dir += 1.0

        max_speed = 520.0
        accel = 2800.0
        target_vx = move_dir * max_speed

        # Плавный разгон и торможение (инерция)
        if self.ship_vx < target_vx:
            self.ship_vx = min(target_vx, self.ship_vx + accel * dt)
        elif self.ship_vx > target_vx:
            self.ship_vx = max(target_vx, self.ship_vx - accel * dt)

        self.ship_x += self.ship_vx * dt
        margin = 45.0
        w = float(self.width or Window.width)
        self.ship_x = max(margin, min(w - margin, self.ship_x))

        # Лёгкий визуальный крен корпуса при движении вбок
        self.ship_tilt = -(self.ship_vx / max_speed) * 18.0
        self.ship_trans.x = self.ship_x
        self.ship_trans.y = self.ship_y
        self.ship_rot.angle = self.ship_tilt

        # Пульсация пламени двигателя
        flame_len = -44.0 - 10.0 * abs(math.sin(self.total_time * 28.0))
        self.flame_tri.points = (-10.0, -24.0, 10.0, -24.0, 0.0, flame_len)

        # Передаём uniform-переменные в шейдер звёздного неба
        norm_ship_x = (self.ship_x - w * 0.5) / max(w, 1.0)
        self.sky_canvas['u_time'] = self.total_time
        self.sky_canvas['u_resolution'] = (w, float(self.height or Window.height))
        self.sky_canvas['u_ship_x'] = norm_ship_x
        self.sky_canvas.ask_update()


class StarfieldDemoApp(App):
    def build(self):
        return SpaceShooterDemo()


if __name__ == '__main__':
    StarfieldDemoApp().run()
