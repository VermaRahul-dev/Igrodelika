import math
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.widget import Widget
from kivy.graphics import (
    RenderContext, Color, Mesh, Callback,
    PushMatrix, PopMatrix, Rotate, Translate
)
from kivy.graphics.opengl import glEnable, glDisable, glClear, GL_DEPTH_TEST, GL_DEPTH_BUFFER_BIT
from kivy.graphics.transformation import Matrix


VERTEX_SHADER = """
#ifdef GL_ES
    precision highp float;
#endif

attribute vec3 vPosition;
attribute vec2 vTexCoords0;

uniform mat4 modelview_mat;
uniform mat4 projection_mat;

varying vec2 tex_coord0;

void main(void) {
    tex_coord0 = vTexCoords0;
    gl_Position = projection_mat * modelview_mat * vec4(vPosition, 1.0);
}
"""

FRAGMENT_SHADER = """
#ifdef GL_ES
    precision highp float;
#endif

varying vec2 tex_coord0;
uniform vec4 color;

void main(void) {
    gl_FragColor = color;
}
"""


class Room3DWidget(Widget):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Передаём оба шейдера сразу при создании RenderContext
        self.canvas = RenderContext(
            use_parent_projection=False,
            use_parent_modelview=False,
            vs=VERTEX_SHADER,
            fs=FRAGMENT_SHADER
        )

        # Позиция камеры: [x, y (высота глаз), z]
        self.cam_pos = [0.0, 1.6, 4.0]
        self.yaw = 0.0
        self.pitch = 0.0

        self.keys = set()
        self.last_mouse = None

        Window.bind(
            on_key_down=self._on_key_down,
            on_key_up=self._on_key_up,
            on_resize=self._update_projection
        )

        self._build_scene()
        self._update_projection()
        Clock.schedule_interval(self.update, 1.0 / 60.0)

    def _update_projection(self, *args):
        aspect = Window.width / float(Window.height or 1)
        proj = Matrix()
        proj.perspective(60.0, aspect, 0.1, 100.0)
        self.canvas['projection_mat'] = proj

    def _enable_depth(self, *args):
        glEnable(GL_DEPTH_TEST)
        glClear(GL_DEPTH_BUFFER_BIT)

    def _disable_depth(self, *args):
        glDisable(GL_DEPTH_TEST)

    def _add_quad(self, p1, p2, p3, p4, rgba):
        vertices = []
        for p in (p1, p2, p3, p4):
            vertices.extend([p[0], p[1], p[2], 0.0, 0.0])
        indices = [0, 1, 2, 2, 3, 0]

        Color(*rgba)
        Mesh(
            vertices=vertices,
            indices=indices,
            fmt=[(b'vPosition', 3, 'float'), (b'vTexCoords0', 2, 'float')],
            mode='triangles'
        )

    def _build_scene(self):
        H = 3.0       # Высота потолка
        W = 4.0       # Полуширина комнат (итого 8м)
        DOOR_W = 1.2  # Полуширина дверного проёма
        DOOR_H = 2.2  # Высота дверного проёма

        floor_color = (0.45, 0.45, 0.48, 1.0)    # Серый пол
        ceil_color = (0.88, 0.85, 0.78, 1.0)     # Светло-бежевый потолок
        wall_brown_1 = (0.42, 0.25, 0.14, 1.0)   # Коричневые стены
        wall_brown_2 = (0.34, 0.20, 0.11, 1.0)   # Тёмно-коричневые (боковые)
        wall_brown_3 = (0.50, 0.31, 0.18, 1.0)   # Светло-коричневая перегородка

        with self.canvas:
            # Включаем буфер глубины перед отрисовкой 3D
            Callback(self._enable_depth)

            PushMatrix()
            self.rot_pitch = Rotate(angle=0, axis=(1, 0, 0))
            self.rot_yaw = Rotate(angle=0, axis=(0, 1, 0))
            self.trans_cam = Translate(0, 0, 0)

            # === КОМНАТА 1 (Z от 0 до +6) ===
            self._add_quad((-W, 0, 0), (W, 0, 0), (W, 0, 6), (-W, 0, 6), floor_color)
            self._add_quad((-W, H, 0), (W, H, 0), (W, H, 6), (-W, H, 6), ceil_color)
            self._add_quad((-W, 0, 6), (W, 0, 6), (W, H, 6), (-W, H, 6), wall_brown_1)
            self._add_quad((-W, 0, 0), (-W, 0, 6), (-W, H, 6), (-W, H, 0), wall_brown_2)
            self._add_quad((W, 0, 0), (W, 0, 6), (W, H, 6), (W, H, 0), wall_brown_2)

            # === ПЕРЕГОРОДКА С ДВЕРНЫМ ПРОЁМОМ (Z = 0) ===
            self._add_quad((-W, 0, 0), (-DOOR_W, 0, 0), (-DOOR_W, H, 0), (-W, H, 0), wall_brown_3)
            self._add_quad((DOOR_W, 0, 0), (W, 0, 0), (W, H, 0), (DOOR_W, H, 0), wall_brown_3)
            self._add_quad((-DOOR_W, DOOR_H, 0), (DOOR_W, DOOR_H, 0),
                           (DOOR_W, H, 0), (-DOOR_W, H, 0), wall_brown_3)

            # === КОМНАТА 2 (Z от -6 до 0) ===
            self._add_quad((-W, 0, -6), (W, 0, -6), (W, 0, 0), (-W, 0, 0), floor_color)
            self._add_quad((-W, H, -6), (W, H, -6), (W, H, 0), (-W, H, 0), ceil_color)
            self._add_quad((-W, 0, -6), (W, 0, -6), (W, H, -6), (-W, H, -6), wall_brown_1)
            self._add_quad((-W, 0, -6), (-W, 0, 0), (-W, H, 0), (-W, H, -6), wall_brown_2)
            self._add_quad((W, 0, -6), (W, 0, 0), (W, H, 0), (W, H, -6), wall_brown_2)

            PopMatrix()

            # Возвращаем состояние OpenGL для корректной работы UI Kivy
            Callback(self._disable_depth)

    def _on_key_down(self, window, key, scancode, codepoint, modifier):
        self.keys.add(key)

    def _on_key_up(self, window, key, scancode):
        self.keys.discard(key)

    def on_touch_down(self, touch):
        self.last_mouse = (touch.x, touch.y)
        return True

    def on_touch_move(self, touch):
        if self.last_mouse:
            dx = touch.x - self.last_mouse[0]
            dy = touch.y - self.last_mouse[1]
            self.yaw += dx * 0.25
            self.pitch = max(-85.0, min(85.0, self.pitch - dy * 0.25))
            self.last_mouse = (touch.x, touch.y)
        return True

    def update(self, dt):
        speed = 4.0 * dt
        rad = math.radians(self.yaw)
        forward_x = math.sin(rad)
        forward_z = -math.cos(rad)
        right_x = math.cos(rad)
        right_z = math.sin(rad)

        if 119 in self.keys or 273 in self.keys:  # W / Вверх
            self.cam_pos[0] += forward_x * speed
            self.cam_pos[2] += forward_z * speed
        if 115 in self.keys or 274 in self.keys:  # S / Вниз
            self.cam_pos[0] -= forward_x * speed
            self.cam_pos[2] -= forward_z * speed
        if 97 in self.keys or 276 in self.keys:   # A / Влево
            self.cam_pos[0] -= right_x * speed
            self.cam_pos[2] -= right_z * speed
        if 100 in self.keys or 275 in self.keys:  # D / Вправо
            self.cam_pos[0] += right_x * speed
            self.cam_pos[2] += right_z * speed

        self.rot_pitch.angle = self.pitch
        self.rot_yaw.angle = self.yaw
        self.trans_cam.x = -self.cam_pos[0]
        self.trans_cam.y = -self.cam_pos[1]
        self.trans_cam.z = -self.cam_pos[2]


class Demo3DApp(App):
    def build(self):
        return Room3DWidget()


if __name__ == '__main__':
    Demo3DApp().run()
