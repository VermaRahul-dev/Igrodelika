import math
from pathlib import Path
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.widget import Widget
from kivy.graphics import (
    RenderContext, Color, Mesh, Callback,
    PushMatrix, PopMatrix, Rotate, Translate, Scale
)
from kivy.graphics.opengl import (
    glEnable, glDisable, glClear,
    glGetIntegerv, glGetUniformLocation, glUniformMatrix4fv,
    GL_DEPTH_TEST, GL_DEPTH_BUFFER_BIT, GL_CULL_FACE, GL_CURRENT_PROGRAM
)
from kivy.graphics.transformation import Matrix

from asset_kit.manager.asset_manager import AssetManager
from asset_kit.factories.model_factory import ModelFactory
from graphic_kit.m3d.animation3d import ModelAnimator
from graphic_kit.m3d.model import Model


# Имена ассетов без расширений
MODEL = 'chairDesk'
CHARACTER_BUNDLE = 'mych'
TEXTURE_WALL = 'brick'
TEXTURE_FLOOR = 'wood'
TEXTURE_CEILING = 'metal'
SHADER_LIT3D = 'lit3d'
SHADER_SKINNED3D = 'skinned3d'

# Переключатель режима скиннинга: True -> GPU (u_bones), False -> CPU (numpy)
USE_GPU_SKINNING = True

# Плотность повторения текстуры (количество плиток на 1 метр поверхности)
UV_SCALE_WALL = 0.5
UV_SCALE_FLOOR = 0.5
UV_SCALE_CEILING = 0.5


class Room3DWidget(Widget):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        self.assets = AssetManager.default()
        self.assets.prepend_paths(Path(__file__).resolve().parent)

        shader_lit = self.assets.load_shader(SHADER_LIT3D)
        self.canvas = RenderContext(
            use_parent_projection=False,
            use_parent_modelview=False,
            vs=shader_lit.vertex_source,
            fs=shader_lit.fragment_source,
        )

        self.skinned_canvas: RenderContext | None = None

        self.cam_pos = [0.0, 1.6, 4.0]
        self.yaw = 0.0
        self.pitch = 0.0

        self.keys = set()
        self.last_mouse = None

        # Состояние скелетной анимации персонажа
        self.char_src: Model | None = None
        self.char_posed: Model | None = None
        self.animator: ModelAnimator | None = None
        self.char_kivy_meshes: list[tuple[Mesh, object]] = []

        Window.bind(
            on_key_down=self._on_key_down,
            on_key_up=self._on_key_up,
            on_resize=self._update_projection,
        )

        self._build_scene()
        self._update_projection()
        # self._build_scene()
        # self._update_projection()
        #Clock.schedule_once(self._update_projection, 0)  # Обновит матрицы после реального создания окна
        Clock.schedule_interval(self.update, 1.0 / 60.0)

    def _update_projection(self, *args):
        aspect = Window.width / float(Window.height or 1)
        proj = Matrix()
        proj.perspective(60.0, aspect, 0.1, 100.0)
        self.canvas['projection_mat'] = proj
        if self.skinned_canvas is not None:
            self.skinned_canvas['projection_mat'] = proj

    def _begin_3d(self, *args):
        glEnable(GL_DEPTH_TEST)
        glEnable(GL_CULL_FACE)
        glClear(GL_DEPTH_BUFFER_BIT)

    def _begin_skinned(self, *args):
        glEnable(GL_DEPTH_TEST)
        glEnable(GL_CULL_FACE)
        if self.animator is not None and self.animator.gpu_skinning:
            prog = glGetIntegerv(GL_CURRENT_PROGRAM)[0]
            loc = glGetUniformLocation(prog, b'u_bones')
            if loc >= 0:
                glUniformMatrix4fv(
                    loc,
                    self.animator.max_bones,
                    False,
                    self.animator.skin_matrices.tobytes(),
                )

    def _end_3d(self, *args):
        glDisable(GL_CULL_FACE)
        glDisable(GL_DEPTH_TEST)

    def _load_repeating_texture(self, name: str | None):
        if not name:
            return None
        tex_asset = self.assets.load_texture(name)
        if tex_asset is not None:
            tex_asset.set_wrap('repeat')
        return tex_asset

    def _draw_model(
        self,
        model: Model,
        pos=(0.0, 0.0, 0.0),
        scale=1.0,
        rot_y=0.0,
        offset=(0.0, 0.0, 0.0),
        track_meshes: list | None = None,
    ):
        """Отрисовывает Model в текущем активном canvas / RenderContext."""
        PushMatrix()
        Translate(*pos)
        if rot_y:
            Rotate(angle=rot_y, axis=(0, 1, 0))
        if scale != 1.0:
            Scale(scale, scale, scale)
        if offset != (0.0, 0.0, 0.0):
            Translate(*offset)

        for part in model.iter_parts():
            if part.mesh is None or part.mesh.vertices is None:
                continue

            if part.double_sided:
                Callback(lambda *_: glDisable(GL_CULL_FACE))

            kivy_tex = part.texture.native if part.texture is not None else None
            Color(*part.color)
            k_mesh = Mesh(
                vertices=memoryview(part.mesh.vertices),
                indices=memoryview(part.mesh.indices),
                fmt=part.mesh.format.kivy_fmt,
                mode=part.draw_mode,
                texture=kivy_tex,
            )
            if track_meshes is not None:
                track_meshes.append((k_mesh, part))

            if part.double_sided:
                Callback(lambda *_: glEnable(GL_CULL_FACE))

        PopMatrix()

    def _fit_transform(self, model: Model, target_height: float = 1.5):
        """Вычисляет scale и offset, чтобы модель встала на пол (Y=0) нужной высоты."""
        if model.bounding_type == 'aabb3d' and model.bounding is not None:
            min_x, min_y, min_z, max_x, max_y, max_z = model.bounding
            max_dim = max(max_x - min_x, max_y - min_y, max_z - min_z) or 1.0
            scale = target_height / max_dim
            cx = (min_x + max_x) * 0.5
            cz = (min_z + max_z) * 0.5
            return scale, (-cx, -min_y, -cz)
        return 1.0, (0.0, 0.0, 0.0)

    def _build_scene(self):
        H = 3.0       # Высота потолка
        W = 8.0       # Ширина комнат (X от -4 до +4)
        D = 6.0       # Глубина каждой комнаты (6м)
        DOOR_W = 2.4  # Полная ширина дверного проёма
        DOOR_H = 2.2  # Высота дверного проёма

        wall_tex = self._load_repeating_texture(TEXTURE_WALL)
        floor_tex = self._load_repeating_texture(TEXTURE_FLOOR)
        ceil_tex = self._load_repeating_texture(TEXTURE_CEILING)

        white = (1.0, 1.0, 1.0, 1.0)
        floor_color = white if floor_tex else (0.45, 0.45, 0.48, 1.0)
        ceil_color = white if ceil_tex else (0.88, 0.85, 0.78, 1.0)
        wall_color = white if wall_tex else (0.42, 0.25, 0.14, 1.0)

        floor_model = ModelFactory.plane(W, D, axis='xz', uv_scale=UV_SCALE_FLOOR, texture=floor_tex, color=floor_color)
        ceil_model = ModelFactory.plane(W, D, axis='xz', uv_scale=UV_SCALE_CEILING, texture=ceil_tex, color=ceil_color)
        end_wall = ModelFactory.plane(W, H, axis='xy', uv_scale=UV_SCALE_WALL, texture=wall_tex, color=wall_color)
        side_wall = ModelFactory.plane(D, H, axis='zy', uv_scale=UV_SCALE_WALL, texture=wall_tex, color=wall_color)
        door_wall = ModelFactory.wall_with_door(
            W, H, door_width=DOOR_W, door_height=DOOR_H,
            uv_scale=UV_SCALE_WALL, texture=wall_tex, color=wall_color,
        )

        # Загружаем статическую модель (.obj)
        chair_model = None
        try:
            chair_model = self.assets.load_model(MODEL)
        except FileNotFoundError:
            print(f'[3D Demo] Модель {MODEL!r} не найдена.')

        # Загружаем бандл персонажа (.model) со скином, шейдером и анимациями
        try:
            self.char_src = self.assets.load_model_bundle(CHARACTER_BUNDLE)
            self.animator = ModelAnimator(self.char_src, gpu_skinning=USE_GPU_SKINNING)
            self.char_posed = self.animator.posed
            if self.animator.clip_names:
                self.animator.play(self.animator.clip_names[0])

            if self.animator.gpu_skinning:
                char_shader = (
                    self.char_src.primary_part.shader
                    if self.char_src.primary_part is not None and self.char_src.primary_part.shader is not None
                    else self.assets.load_shader(SHADER_SKINNED3D)
                )
                self.skinned_canvas = RenderContext(
                    use_parent_projection=False,
                    use_parent_modelview=False,
                    vs=char_shader.vertex_source,
                    fs=char_shader.fragment_source,
                )
                if not self.skinned_canvas.shader.success:
                    print('[3D Demo] Skinned shader error:', self.skinned_canvas.shader.log)

            mode_label = 'GPU-скиннинг' if self.animator.gpu_skinning else 'CPU-скиннинг'
            print(f'[3D Demo] Персонаж {CHARACTER_BUNDLE!r} загружен ({mode_label}). Анимации (1..0): {self.animator.clip_names}')
        except FileNotFoundError:
            print(f'[3D Demo] Бандл персонажа {CHARACTER_BUNDLE!r} не найден. Искали в: {self.assets.get_paths("models")}')

        # === 1. СТАТИЧЕСКАЯ СЦЕНА (и персонаж, если включён CPU-скиннинг) ===
        with self.canvas:
            Callback(self._begin_3d)

            PushMatrix()
            self.rot_pitch = Rotate(angle=0, axis=(1, 0, 0))
            self.rot_yaw = Rotate(angle=0, axis=(0, 1, 0))
            self.trans_cam = Translate(0, 0, 0)

            # КОМНАТА 1 (Z от 0 до +6, центр Z = +3)
            self._draw_model(floor_model, pos=(0.0, 0.0, 3.0))
            self._draw_model(ceil_model, pos=(0.0, H, 3.0))
            self._draw_model(end_wall, pos=(0.0, H * 0.5, 6.0))
            self._draw_model(side_wall, pos=(-W * 0.5, H * 0.5, 3.0))
            self._draw_model(side_wall, pos=(W * 0.5, H * 0.5, 3.0))

            # ПЕРЕГОРОДКА С ДВЕРНЫМ ПРОЁМОМ (Z = 0)
            self._draw_model(door_wall, pos=(0.0, H * 0.5, 0.0))

            # КОМНАТА 2 (Z от -6 до 0, центр Z = -3)
            self._draw_model(floor_model, pos=(0.0, 0.0, -3.0))
            self._draw_model(ceil_model, pos=(0.0, H, -3.0))
            self._draw_model(end_wall, pos=(0.0, H * 0.5, -6.0))
            self._draw_model(side_wall, pos=(-W * 0.5, H * 0.5, -3.0))
            self._draw_model(side_wall, pos=(W * 0.5, H * 0.5, -3.0))

            # КРЕСЛО В ЛЕВОЙ ЧАСТИ ВТОРОЙ КОМНАТЫ
            if chair_model is not None:
                c_scale, c_off = self._fit_transform(chair_model, target_height=1.2)
                self._draw_model(chair_model, pos=(-1.2, 0.0, -3.0), scale=c_scale, offset=c_off)

            # ПЕРСОНАЖ В РЕЖИМЕ CPU-СКИННИНГА
            if self.char_posed is not None and (self.animator is None or not self.animator.gpu_skinning):
                ch_scale, ch_off = self._fit_transform(self.char_posed, target_height=1.7)
                self._draw_model(
                    self.char_posed,
                    pos=(0.8, 0.0, -3.0),
                    scale=ch_scale,
                    offset=ch_off,
                    track_meshes=self.char_kivy_meshes,
                )

            PopMatrix()
            Callback(self._end_3d)

        # === 2. ПЕРСОНАЖ В РЕЖИМЕ GPU-СКИННИНГА (skinned3d + glUniformMatrix4fv) ===
        if self.char_posed is not None and self.skinned_canvas is not None:
            with self.skinned_canvas:
                Callback(self._begin_skinned)

                PushMatrix()
                self.sk_rot_pitch = Rotate(angle=0, axis=(1, 0, 0))
                self.sk_rot_yaw = Rotate(angle=0, axis=(0, 1, 0))
                self.sk_trans_cam = Translate(0, 0, 0)

                ch_scale, ch_off = self._fit_transform(self.char_posed, target_height=1.7)
                self._draw_model(
                    self.char_posed,
                    pos=(0.8, 0.0, -3.0),
                    scale=ch_scale,
                    offset=ch_off,
                )

                PopMatrix()
                Callback(self._end_3d)

            self.canvas.add(self.skinned_canvas)

    def _on_key_down(self, window, key, scancode, codepoint, modifier):
        self.keys.add(key)
        # Цифры 1..9 (коды 49..57) и 0 (код 48 -> индекс 9) переключают все 10 клипов
        if self.animator is not None and self.animator.clip_names:
            idx = -1
            if 49 <= key <= 57:
                idx = key - 49
            elif key == 48:
                idx = 9
            if 0 <= idx < len(self.animator.clip_names):
                name = self.animator.clip_names[idx]
                self.animator.play(name)
                print(f'[3D Demo] Анимация [{(idx + 1) % 10}]: {name}')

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

        # Обновляем анимацию персонажа (GPU или CPU в зависимости от USE_GPU_SKINNING)
        if self.animator is not None and self.animator.update(dt):
            if self.animator.gpu_skinning and self.skinned_canvas is not None:
                self.skinned_canvas.ask_update()
            else:
                for k_mesh, part in self.char_kivy_meshes:
                    if part.mesh is not None and part.mesh.vertices is not None:
                        k_mesh.vertices = memoryview(part.mesh.vertices)
                        k_mesh.flag_update()
                self.canvas.ask_update()

        self.rot_pitch.angle = self.pitch
        self.rot_yaw.angle = self.yaw
        self.trans_cam.x = -self.cam_pos[0]
        self.trans_cam.y = -self.cam_pos[1]
        self.trans_cam.z = -self.cam_pos[2]

        if self.skinned_canvas is not None:
            self.sk_rot_pitch.angle = self.pitch
            self.sk_rot_yaw.angle = self.yaw
            self.sk_trans_cam.x = -self.cam_pos[0]
            self.sk_trans_cam.y = -self.cam_pos[1]
            self.sk_trans_cam.z = -self.cam_pos[2]


class Demo3DApp(App):
    def build(self):
        return Room3DWidget()


if __name__ == '__main__':
    Demo3DApp().run()
