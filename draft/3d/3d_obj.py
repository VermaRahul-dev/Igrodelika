from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from kivy.app import App
from kivy.core.window import Window
from kivy.uix.widget import Widget

from asset_kit.factories.model_factory import ModelFactory
from asset_kit.manager.asset_manager import AssetManager
from backend.kivy.kivy_impl import get_kivy_engine
from di.engine import Engine
from game_kit.worlds.world3d.object3d import GameObject3D
from game_kit.worlds.world3d.world3d import World3D
from graphic_kit.renderers.scene3d_renderer import Scene3DRenderer
from input_kit.state import InputState

TEXTURE_WALL = 'brick'
TEXTURE_FLOOR = 'wood'
TEXTURE_CEILING = 'metal'
SHADER_LIT3D = 'lit3d'
SHADER_SKINNED3D = 'skinned3d'
MANIFEST_NAME = 'scene_3d'

UV_SCALE_WALL = 0.5
UV_SCALE_FLOOR = 0.5
UV_SCALE_CEILING = 0.5

ROOM_W = 8.0
ROOM_D = 6.0
ROOM_H = 3.0
DOOR_W = 2.4
DOOR_H = 2.2


class Room3DWidget(Widget):
    def __init__(self, manifest_name: str = MANIFEST_NAME, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.assets = AssetManager.default()
        

        self.g3d = Engine.create_graphic3d()
        self.renderer = Scene3DRenderer(
            self.g3d,
            self.assets,
            lit_shader=SHADER_LIT3D,
            skinned_shader=SHADER_SKINNED3D,
        )
        self.canvas = self.renderer.canvas

        self.world = World3D()
        self.first_person: bool = True
        self.is_running: bool = False
        self.is_crouching: bool = False

        self._active_pointer_id: int | None = None
        self._last_pointer_pos: tuple[float, float] | None = None

        self.player: GameObject3D | None = None
        self.npc: GameObject3D | None = None

        Window.bind(on_resize=self._update_projection)

        self._build_scene(manifest_name)
        self._update_projection()

        Engine.loop.set_tick_callback(self.on_tick)
        Engine.loop.start()

    def _update_projection(self, *_args: Any) -> None:
        self.renderer.set_viewport(Window.width, Window.height)

    def _load_repeating_texture(self, name: str | None) -> Any:
        if not name:
            return None
        tex_asset = self.assets.load_texture(name)
        if tex_asset is not None:
            tex_asset.set_wrap('repeat')
        return tex_asset

    def _load_manifest_asset(self, name: str) -> dict[str, Any]:
        return self.assets.load_world_bundle("scene_3d")
      

    def _build_scene(self, manifest_name: str = MANIFEST_NAME) -> None:
        # 1. Загружаем бандл scene_3d.world (текстуры с wrap=repeat + мир + object_types + spawn)
        if hasattr(self.assets, 'load_world'):
            world_spec = self.assets.load_world(manifest_name)
        else:
            bundle = self.assets.load_bundle(manifest_name)
            worlds = bundle.get('worlds', {}) if isinstance(bundle, dict) else {}
            world_spec = worlds.get(manifest_name) or next(iter(worlds.values()))

        # 2. Текстуры уже загружены TextureSectionHandler с wrap='repeat'
        wall_tex = self.assets.load_texture(TEXTURE_WALL)
        floor_tex = self.assets.load_texture(TEXTURE_FLOOR)
        ceil_tex = self.assets.load_texture(TEXTURE_CEILING)

        white = (1.0, 1.0, 1.0, 1.0)
        floor_color = white if floor_tex else (0.45, 0.45, 0.48, 1.0)
        ceil_color = white if ceil_tex else (0.88, 0.85, 0.78, 1.0)
        wall_color = white if wall_tex else (0.42, 0.25, 0.14, 1.0)

        floor_model = ModelFactory.plane(ROOM_W, ROOM_D, axis='xz', uv_scale=UV_SCALE_FLOOR, texture=floor_tex, color=floor_color)
        ceil_model = ModelFactory.plane(ROOM_W, ROOM_D, axis='xz', uv_scale=UV_SCALE_CEILING, texture=ceil_tex, color=ceil_color)
        end_wall = ModelFactory.plane(ROOM_W, ROOM_H, axis='xy', uv_scale=UV_SCALE_WALL, texture=wall_tex, color=wall_color)
        side_wall = ModelFactory.plane(ROOM_D, ROOM_H, axis='zy', uv_scale=UV_SCALE_WALL, texture=wall_tex, color=wall_color)
        door_wall = ModelFactory.wall_with_door(
            ROOM_W, ROOM_H, door_width=DOOR_W, door_height=DOOR_H,
            uv_scale=UV_SCALE_WALL, texture=wall_tex, color=wall_color,
        )

        for room_z in (3.0, -3.0):
            self.renderer.add_static_model(floor_model, pos=(0.0, 0.0, room_z))
            self.renderer.add_static_model(ceil_model, pos=(0.0, ROOM_H, room_z))
            self.renderer.add_static_model(side_wall, pos=(-ROOM_W * 0.5, ROOM_H * 0.5, room_z))
            self.renderer.add_static_model(side_wall, pos=(ROOM_W * 0.5, ROOM_H * 0.5, room_z))

        self.renderer.add_static_model(end_wall, pos=(0.0, ROOM_H * 0.5, 6.0))
        self.renderer.add_static_model(door_wall, pos=(0.0, ROOM_H * 0.5, 0.0))
        self.renderer.add_static_model(end_wall, pos=(0.0, ROOM_H * 0.5, -6.0))

        # 3. Собираем 3D-мир из загруженного манифеста
        self.world.build(world_spec)

        self.npc = self.world.entities.get('hero')
        self.player = self.world.entities.get('player')

        if self.player is not None:
            self.player.visible = True

        print('[3D Demo] WASD — шаг, Shift — бег/ходьба, Space — сидеть/встать, V — камера 1/3 лицо, 1..0 — клипы NPC')
        self.renderer.attach_world(self.world)
        self.world.update(0.016)
        self.renderer.sync()

        if self.player is not None and self.first_person:
            self.player.visible = False
            self.renderer.rebuild()
            self._sync_camera_to_player()
            self.renderer.sync()
            
    # ------------------------------------------------------------------ #
    #  Прокидывание тачей/мыши Kivy в Engine.inputs
    # ------------------------------------------------------------------ #

    def on_touch_down(self, touch: Any) -> bool:
        Engine.inputs.feed_touch_down(touch)
        return True

    def on_touch_move(self, touch: Any) -> bool:
        Engine.inputs.feed_touch_move(touch)
        return True

    def on_touch_up(self, touch: Any) -> bool:
        Engine.inputs.feed_touch_up(touch)
        return True

    # ------------------------------------------------------------------ #
    #  Камера от 1-го и 3-го лица (с учётом приседания)
    # ------------------------------------------------------------------ #

    def _sync_camera_to_player(self) -> None:
        if self.player is None:
            return

        self.player.ry = 180.0 - self.renderer.yaw

        yaw_rad = math.radians(self.renderer.yaw)
        pitch_rad = math.radians(self.renderer.pitch)

        forward_x = math.sin(yaw_rad)
        forward_z = -math.cos(yaw_rad)
        right_x = math.cos(yaw_rad)
        right_z = math.sin(yaw_rad)

        if self.first_person:
            cx = self.player.x + forward_x * 0.15
            cy = 1.05 if self.is_crouching else 1.55
            cz = self.player.z + forward_z * 0.15
        else:
            cam_dist = 2.6
            shoulder_offset = 0.35
            target_y = 0.85 if self.is_crouching else 1.15

            dir_x = -forward_x * math.cos(pitch_rad) + right_x * (shoulder_offset / cam_dist)
            dir_y = -math.sin(pitch_rad)
            dir_z = -forward_z * math.cos(pitch_rad) + right_z * (shoulder_offset / cam_dist)
            d_len = math.hypot(dir_x, dir_y, dir_z) or 1.0
            dir_x /= d_len
            dir_y /= d_len
            dir_z /= d_len

            origin = (self.player.x, target_y, self.player.z)
            wall_dist = self.world.raycast_environment(origin, (dir_x, dir_y, dir_z), max_distance=cam_dist)
            safe_dist = max(0.8, (wall_dist - 0.25) if wall_dist is not None else cam_dist)

            cx = origin[0] + dir_x * safe_dist
            cy = max(0.35, min(ROOM_H - 0.2, origin[1] + dir_y * safe_dist))
            cz = origin[2] + dir_z * safe_dist

        self.renderer.cam_pos[0] = cx
        self.renderer.cam_pos[1] = cy
        self.renderer.cam_pos[2] = cz
        self.g3d.set_camera((cx, cy, cz), self.renderer.yaw, self.renderer.pitch)

    # ------------------------------------------------------------------ #
    #  Выбор подходящего анимационного клипа игрока
    # ------------------------------------------------------------------ #

    def _update_player_animation(self, moving: bool) -> None:
        if self.player is None or not self.player.clip_names:
            return

        clips = self.player.clip_names
        idle_clip = next((c for c in clips if 'idle' in c.lower()), clips[0])
        walk_clip = next((c for c in clips if 'walk' in c.lower()), idle_clip)
        run_clip = next((c for c in clips if 'run' in c.lower() or 'sprint' in c.lower()), walk_clip)
        crouch_clip = next((c for c in clips if 'crouch' in c.lower() or 'sit' in c.lower()), idle_clip)

        if self.is_crouching:
            desired = crouch_clip
            should_loop = False
        elif moving:
            desired = run_clip if self.is_running else walk_clip
            should_loop = True
        else:
            desired = idle_clip
            should_loop = True

        if self.player.state != desired or self.player.loop_anim != should_loop:
            self.player.play_clip(desired, loop=should_loop)

    # ------------------------------------------------------------------ #
    #  Главный тик от Engine.loop (InputState -> World3D -> Scene3DRenderer)
    # ------------------------------------------------------------------ #

    def _process_input(self, dt: float, inp: InputState) -> None:
        # 1. Обзор мышью/тачем через InputState.pointers
        active_ptr = None
        if self._active_pointer_id is not None:
            p = inp.pointers.get(self._active_pointer_id)
            if p is not None and p.active and not p.just_released:
                active_ptr = p
            else:
                self._active_pointer_id = None
                self._last_pointer_pos = None

        if active_ptr is None:
            for pid, p in inp.pointers.items():
                if p.active and not p.just_released:
                    self._active_pointer_id = pid
                    self._last_pointer_pos = (p.x, p.y)
                    active_ptr = p
                    break

        if active_ptr is not None and self._last_pointer_pos is not None:
            dx = active_ptr.x - self._last_pointer_pos[0]
            dy = active_ptr.y - self._last_pointer_pos[1]
            self.renderer.yaw += dx * 0.25
            self.renderer.pitch = max(-85.0, min(85.0, self.renderer.pitch + dy * 0.25))
            self._last_pointer_pos = (active_ptr.x, active_ptr.y)

        # 2. Переключение вида 1-е / 3-е лицо по V
        if inp.is_key_just_pressed('v') and self.player is not None:
            self.first_person = not self.first_person
            self.player.visible = not self.first_person
            self.renderer.rebuild()
            self.world.update(0.0)
            self._sync_camera_to_player()
            self.renderer.sync()

        # 3. Переключение клипов NPC клавишами 1..0
        if self.npc is not None and self.npc.clip_names:
            for idx, key_name in enumerate(('1', '2', '3', '4', '5', '6', '7', '8', '9', '0')):
                if idx < len(self.npc.clip_names) and inp.is_key_just_pressed(key_name):
                    self.npc.play_clip(self.npc.clip_names[idx])

        if self.player is None:
            return

        # 4. Shift — переключение ходьба / бег, Space (удерживание) — сидеть
        if inp.is_key_just_pressed('shift'):
            self.is_running = not self.is_running
            print(f'[3D Demo] Режим передвижения: {"Бег" if self.is_running else "Ходьба"}')

        if inp.is_key_just_pressed('space'):
            self.is_crouching = not self.is_crouching
            print(f'[3D Demo] Стойка: {"Сидя" if self.is_crouching else "Стоя"}')

        # 5. Направление движения по WASD / стрелкам
        rad = math.radians(self.renderer.yaw)
        forward_x = math.sin(rad)
        forward_z = -math.cos(rad)
        right_x = math.cos(rad)
        right_z = math.sin(rad)

        move_x = 0.0
        move_z = 0.0
        if inp.is_key_down('w') or inp.is_key_down('up'):
            move_x += forward_x
            move_z += forward_z
        if inp.is_key_down('s') or inp.is_key_down('down'):
            move_x -= forward_x
            move_z -= forward_z
        if inp.is_key_down('a') or inp.is_key_down('left'):
            move_x -= right_x
            move_z -= right_z
        if inp.is_key_down('d') or inp.is_key_down('right'):
            move_x += right_x
            move_z += right_z

        length = math.hypot(move_x, move_z)
        moving = length > 1e-5

        if self.is_crouching:
            target_speed = 1.6
        elif self.is_running:
            target_speed = 6.0
        else:
            target_speed = 3.2

        rb = self.player.rigid_body
        if rb is not None:
            if moving:
                rb.set_velocity_along_axis(move_x, 0.0, move_z, target_speed, normalize=True)
            else:
                rb.speed_x = 0.0
                rb.speed_z = 0.0
        elif moving:
            self.player.x += (move_x / length) * target_speed * dt
            self.player.z += (move_z / length) * target_speed * dt

        self._update_player_animation(moving)

    def on_tick(self, dt: float, input_state: InputState) -> None:
        self._process_input(dt, input_state)
        self.world.update(dt)
        self._sync_camera_to_player()
        self.renderer.sync()


class Demo3DApp(App):
    def build(self) -> Room3DWidget:
        get_kivy_engine()
        return Room3DWidget()


if __name__ == '__main__':
    Demo3DApp().run()
