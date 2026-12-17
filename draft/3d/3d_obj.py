from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.widget import Widget

from asset_kit.factories.model_factory import ModelFactory
from asset_kit.manager.asset_manager import AssetManager
from game_kit.worlds.world3d.object3d import GameObject3D
from game_kit.worlds.world3d.world3d import World3D
from backend.kivy.kivy_graphic3d import KivyGraphic3D
from graphic_kit.renderers.scene3d_renderer import Scene3DRenderer

MODEL = 'chairDesk'
CHARACTER_BUNDLE = 'mych'
TEXTURE_WALL = 'brick'
TEXTURE_FLOOR = 'wood'
TEXTURE_CEILING = 'metal'
SHADER_LIT3D = 'lit3d'
SHADER_SKINNED3D = 'skinned3d'

USE_GPU_SKINNING = True
UV_SCALE_WALL = 0.5
UV_SCALE_FLOOR = 0.5
UV_SCALE_CEILING = 0.5

ROOM_W = 8.0
ROOM_D = 6.0
ROOM_H = 3.0
DOOR_W = 2.4
DOOR_H = 2.2
PLAYER_RADIUS = 0.35

SCENE_MANIFEST: dict[str, Any] = {
    'ground_y': 0.0,
    'gravity': 0.0,
    'camera': {'pos': (0.0, 1.55, 3.5), 'yaw': 0.0, 'pitch': 0.0},
    'objects': [
        {
            'id': 'npc',
            'kind': 'npc',
            'model': CHARACTER_BUNDLE,
            'pos': (0.8, 0.0, -3.0),
            'fit_height': 1.7,
            'gpu_skinning': USE_GPU_SKINNING,
        },
        {
            'id': 'player',
            'kind': 'player',
            'model': CHARACTER_BUNDLE,
            'pos': (0.0, 0.0, 3.5),
            'angle': 180.0,
            'fit_height': 1.7,
            'gpu_skinning': USE_GPU_SKINNING,
        },
        {
            'id': 'chair',
            'kind': 'prop',
            'model': MODEL,
            'pos': (-1.2, 0.0, -3.0),
            'fit_height': 1.2,
            'props': {'pushable': True},
        },
    ],
}


class Room3DWidget(Widget):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.assets = AssetManager.default()
        self.assets.prepend_paths(Path(__file__).resolve().parent)

        self.g3d = KivyGraphic3D()
        self.renderer = Scene3DRenderer(
            self.g3d,
            self.assets,
            lit_shader=SHADER_LIT3D,
            skinned_shader=SHADER_SKINNED3D,
        )
        self.canvas = self.renderer.canvas

        self.world = World3D(ground_y=0.0, gravity=0.0)
        self.keys: set[int] = set()
        self.last_mouse: tuple[float, float] | None = None
        self.first_person: bool = True

        self.player: GameObject3D | None = None
        self.npc: GameObject3D | None = None
        self.chair: GameObject3D | None = None

        Window.bind(
            on_key_down=self._on_key_down,
            on_key_up=self._on_key_up,
            on_resize=self._update_projection,
        )

        self._build_scene()
        self._update_projection()
        Clock.schedule_interval(self.update, 1.0 / 60.0)

    def _update_projection(self, *_args: Any) -> None:
        self.renderer.set_viewport(Window.width, Window.height)

    def _load_repeating_texture(self, name: str | None) -> Any:
        if not name:
            return None
        tex_asset = self.assets.load_texture(name)
        if tex_asset is not None:
            tex_asset.set_wrap('repeat')
        return tex_asset

    def _build_scene(self) -> None:
        wall_tex = self._load_repeating_texture(TEXTURE_WALL)
        floor_tex = self._load_repeating_texture(TEXTURE_FLOOR)
        ceil_tex = self._load_repeating_texture(TEXTURE_CEILING)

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

        # Статическая архитектура комнат
        for room_z in (3.0, -3.0):
            self.renderer.add_static_model(floor_model, pos=(0.0, 0.0, room_z))
            self.renderer.add_static_model(ceil_model, pos=(0.0, ROOM_H, room_z))
            self.renderer.add_static_model(side_wall, pos=(-ROOM_W * 0.5, ROOM_H * 0.5, room_z))
            self.renderer.add_static_model(side_wall, pos=(ROOM_W * 0.5, ROOM_H * 0.5, room_z))

        self.renderer.add_static_model(end_wall, pos=(0.0, ROOM_H * 0.5, 6.0))
        self.renderer.add_static_model(door_wall, pos=(0.0, ROOM_H * 0.5, 0.0))
        self.renderer.add_static_model(end_wall, pos=(0.0, ROOM_H * 0.5, -6.0))

        # Сборка сущностей World3D из манифеста (с защитой от отсутствующих ассетов)
        valid_objects: list[dict[str, Any]] = []
        for spec in SCENE_MANIFEST['objects']:
            model_name = str(spec.get('model', ''))
            try:
                try:
                    self.assets.load_model_bundle(model_name)
                except FileNotFoundError:
                    self.assets.load_model(model_name)
                valid_objects.append(spec)
            except FileNotFoundError:
                print(f'[3D Demo] Ассет {model_name!r} не найден, пропускаем {spec.get("id")!r}.')

        manifest = {**SCENE_MANIFEST, 'objects': valid_objects}
        if hasattr(self.world, 'build'):
            self.world.build(manifest)
        else:
            self.world._build_environment(manifest)
            for idx, spec in enumerate(valid_objects):
                self.world.add_entity(self.world._create_entity_from_spec(spec, idx))

        self.npc = self.world.entities.get('npc')
        self.player = self.world.entities.get('player')
        self.chair = self.world.entities.get('chair')

        if self.player is not None:
            self.player.visible = not self.first_person

        print('[3D Demo] Управление: WASD — ходьба, Мышь — обзор, V — вид 1-е/3-е лицо, 1..0 — клипы NPC')
        self.renderer.attach_world(self.world)

    # ------------------------------------------------------------------ #
    #  3D-коллизии (стены комнат + Collider3D AABB сущностей)
    # ------------------------------------------------------------------ #

    def _entity_half_xz(self, entity: GameObject3D, fallback: float = 0.35) -> tuple[float, float]:
        """Возвращает полуразмеры AABB сущности в плоскости XZ из её Collider3D."""
        col = getattr(entity, 'collider', None)
        if col is not None and hasattr(col, 'get_world_aabb'):
            min_x, _min_y, min_z, max_x, _max_y, max_z = col.get_world_aabb(entity.transform)
            hx = max(0.15, float(max_x - min_x) * 0.5)
            hz = max(0.15, float(max_z - min_z) * 0.5)
            return hx, hz
        return fallback, fallback

    def _resolve_wall_collisions(self, x: float, z: float, radius: float) -> tuple[float, float]:
        """Ограничивает координаты (x, z) стенами двух комнат и дверным проёмом на Z=0."""
        half_w = ROOM_W * 0.5 - radius
        max_z = ROOM_D - radius
        x = max(-half_w, min(half_w, x))
        z = max(-max_z, min(max_z, z))

        wall_half_thick = 0.08 + radius
        door_half_clear = max(0.2, DOOR_W * 0.5 - radius)
        if wall_half_thick > abs(z) and abs(x) > door_half_clear:
            if (wall_half_thick - abs(z)) > (abs(x) - door_half_clear):
                x = math.copysign(door_half_clear, x)
            else:
                z = math.copysign(wall_half_thick, z)

        return x, z


    def _resolve_entity_obstacles(
        self,
        mover: GameObject3D,
        nx: float,
        nz: float,
        mover_r: float,
        *,
        allow_push: bool = False,
    ) -> tuple[float, float]:
        """Разрешает столкновения между mover и остальными GameObject3D по AABB в плоскости XZ."""
        for other in self.world.entities:
            if other is mover or getattr(other, 'destroyed', False):
                continue
            ohx, ohz = self._entity_half_xz(other)
            min_dx = mover_r + ohx
            min_dz = mover_r + ohz

            dx = nx - other.x
            dz = nz - other.z
            if abs(dx) >= min_dx or abs(dz) >= min_dz:
                continue

            pen_x = min_dx - abs(dx)
            pen_z = min_dz - abs(dz)

            # Если объект толкаемый (например, стул) — сначала сдвигаем его
            if allow_push and other.props.get('pushable', False):
                other_r = max(ohx, ohz)
                if pen_z > pen_x:
                    push_x = other.x - math.copysign(pen_x, dx if dx != 0.0 else 1.0)
                    push_z = other.z
                else:
                    push_x = other.x
                    push_z = other.z - math.copysign(pen_z, dz if dz != 0.0 else 1.0)

                push_x, push_z = self._resolve_entity_obstacles(
                    other, push_x, push_z, other_r, allow_push=False
                )
                push_x, push_z = self._resolve_wall_collisions(push_x, push_z, other_r)
                other.transform.set_pos(push_x, other.y, push_z)

                # Пересчитываем остаточное перекрытие, если стул упёрся в стену или NPC
                dx = nx - other.x
                dz = nz - other.z
                if abs(dx) >= min_dx or abs(dz) >= min_dz:
                    continue
                pen_x = min_dx - abs(dx)
                pen_z = min_dz - abs(dz)

            if pen_z > pen_x:
                nx += math.copysign(pen_x, dx if dx != 0.0 else 1.0)
            else:
                nz += math.copysign(pen_z, dz if dz != 0.0 else 1.0)

        return nx, nz


    def _move_player(self, dx: float, dz: float) -> None:
        if self.player is None:
            return
        nx = self.player.x + dx
        nz = self.player.z + dz
        nx, nz = self._resolve_entity_obstacles(self.player, nx, nz, PLAYER_RADIUS, allow_push=True)
        nx, nz = self._resolve_wall_collisions(nx, nz, PLAYER_RADIUS)
        self.player.transform.set_pos(nx, 0.0, nz)

    def _sync_camera_to_player(self) -> None:
        if self.player is None:
            return
        self.player.ry = 180.0 - self.renderer.yaw

        rad = math.radians(self.renderer.yaw)
        forward_x = math.sin(rad)
        forward_z = -math.cos(rad)

        if self.first_person:
            self.renderer.cam_pos[0] = self.player.x + forward_x * 0.12
            self.renderer.cam_pos[1] = 1.55
            self.renderer.cam_pos[2] = self.player.z + forward_z * 0.12
        else:
            cam_dist = 2.0
            cx, cz = self._resolve_wall_collisions(
                self.player.x - forward_x * cam_dist,
                self.player.z - forward_z * cam_dist,
                0.25,
            )
            self.renderer.cam_pos[0] = cx
            self.renderer.cam_pos[1] = 1.85
            self.renderer.cam_pos[2] = cz

    # ------------------------------------------------------------------ #
    #  Ввод и игровой цикл
    # ------------------------------------------------------------------ #

    def _on_key_down(self, _window: Any, key: int, _scancode: int, _codepoint: str, _modifier: Any) -> None:
        self.keys.add(key)

        # V (118): переключение 1-е / 3-е лицо
        if key == 118 and self.player is not None:
            self.first_person = not self.first_person
            self.player.visible = not self.first_person
            self.renderer.rebuild()
            print(f'[3D Demo] Камера: {"1-е лицо" if self.first_person else "3-е лицо"}')

        # 1..0: переключение клипов NPC через GameObject3D.play_clip
        if self.npc is not None and self.npc.clip_names:
            idx = -1
            if 49 <= key <= 57:
                idx = key - 49
            elif key == 48:
                idx = 9
            if 0 <= idx < len(self.npc.clip_names):
                name = self.npc.clip_names[idx]
                self.npc.play_clip(name)
                print(f'[3D Demo] Анимация NPC [{(idx + 1) % 10}]: {name}')

    def _on_key_up(self, _window: Any, key: int, _scancode: int) -> None:
        self.keys.discard(key)

    def on_touch_down(self, touch: Any) -> bool:
        self.last_mouse = (touch.x, touch.y)
        return True

    def on_touch_move(self, touch: Any) -> bool:
        if self.last_mouse is not None:
            dx = touch.x - self.last_mouse[0]
            dy = touch.y - self.last_mouse[1]
            self.renderer.yaw += dx * 0.25
            self.renderer.pitch = max(-85.0, min(85.0, self.renderer.pitch - dy * 0.25))
            self.last_mouse = (touch.x, touch.y)
        return True

    def update(self, dt: float) -> None:
        speed = 3.5 * dt
        rad = math.radians(self.renderer.yaw)
        forward_x = math.sin(rad)
        forward_z = -math.cos(rad)
        right_x = math.cos(rad)
        right_z = math.sin(rad)

        move_x = 0.0
        move_z = 0.0
        if 119 in self.keys or 273 in self.keys:  # W
            move_x += forward_x
            move_z += forward_z
        if 115 in self.keys or 274 in self.keys:  # S
            move_x -= forward_x
            move_z -= forward_z
        if 97 in self.keys or 276 in self.keys:   # A
            move_x -= right_x
            move_z -= right_z
        if 100 in self.keys or 275 in self.keys:  # D
            move_x += right_x
            move_z += right_z

        length = math.hypot(move_x, move_z)
        moving = length > 1e-5
        if moving:
            move_x = (move_x / length) * speed
            move_z = (move_z / length) * speed
            self._move_player(move_x, move_z)

        # Переключаем клип ходьбы/ожидания у игрока через GameObject3D.play_clip
        if self.player is not None and self.player.clip_names:
            clips = self.player.clip_names
            walk_clip = next((c for c in clips if 'walk' in c.lower() or 'run' in c.lower()), clips[0])
            idle_clip = next((c for c in clips if 'idle' in c.lower()), clips[0])
            desired = walk_clip if moving else idle_clip
            if self.player.state != desired:
                self.player.play_clip(desired)

        # Шаг симуляции World3D сам обновляет аниматоры всех GameObject3D
        self.world.update_world(dt)
        self._sync_camera_to_player()
        self.renderer.sync()


class Demo3DApp(App):
    def build(self) -> Room3DWidget:
        return Room3DWidget()


if __name__ == '__main__':
    Demo3DApp().run()
